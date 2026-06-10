#!/usr/bin/env python3
"""Tailor resume and cover letter using LLM or heuristic fallback."""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# Try loading optional LLM client
try:
    import openai
except ImportError:
    openai = None  # type: ignore


def load_env() -> dict:
    """Load .env from repo root if present."""
    env = {}
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.strip() and "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k in ("OPENROUTER_API_KEY", "LLM_PROVIDER")})
    return env


def extract_keywords_heuristic(job_text: str, config: dict) -> list[str]:
    """Match config skills against job text when LLM is unavailable."""
    text_lower = job_text.lower()
    keywords = set()
    skills = config.get("skills", {})
    for category in ["languages", "tools", "hardware", "domains"]:
        for item in skills.get(category, []):
            # Match whole-word or substring for multi-word items
            pattern = re.escape(item.lower())
            if re.search(pattern, text_lower):
                keywords.add(item)
    for job in config.get("experience", []):
        for tool in job.get("tools", []):
            if re.search(re.escape(tool.lower()), text_lower):
                keywords.add(tool)
        for kw in job.get("knowledge", []):
            if re.search(re.escape(kw.lower()), text_lower):
                keywords.add(kw)
    # Also check project tools/knowledge
    for proj in config.get("projects", []):
        for tool in proj.get("tools", []):
            if re.search(re.escape(tool.lower()), text_lower):
                keywords.add(tool)
        for kw in proj.get("knowledge", []):
            if re.search(re.escape(kw.lower()), text_lower):
                keywords.add(kw)
    return sorted(keywords)


def pick_relevant_bullets(job_text: str, config: dict) -> list[dict]:
    """Score bullets by keyword overlap with job text and return top matches per job."""
    text_lower = job_text.lower()
    relevant = []
    for exp in config.get("experience", []):
        scored = []
        for bullet in exp.get("bullets", []):
            words = set(re.findall(r"[a-zA-Z+#]+", bullet.lower()))
            overlap = sum(1 for w in words if w in text_lower)
            scored.append((overlap, bullet))
        scored.sort(reverse=True)
        # Take top 3 bullets, or all if no strong matches
        top = [b for (_, b) in scored[:3]] if scored[0][0] > 0 else exp.get("bullets", [])[:3]
        relevant.append({
            "title": exp.get("title"),
            "company": exp.get("company"),
            "dates": exp.get("dates"),
            "bullets": top,
        })
    return relevant


def build_fallback_tailoring(job_text: str, config: dict) -> dict:
    keywords = extract_keywords_heuristic(job_text, config)
    bullets = pick_relevant_bullets(job_text, config)
    name = config.get("name", "")
    summary = config.get("summary", "")
    skills_str = ", ".join(keywords) if keywords else ""
    tailored_summary = f"{summary} Proficient with {skills_str}." if skills_str else summary
    # Simple cover letter
    cover = (
        f"I reviewed your posting and believe I can contribute to your team's operations. "
        f"I bring a background in {', '.join(config.get('skills', {}).get('domains', [])[:3])} "
        f"and hands-on experience with {', '.join(config.get('skills', {}).get('tools', [])[:4])}. "
        f"I design software and streamline workflows form-fitted to each team's needs, "
        f"and I'm eager to bring that approach to a full-time role.\n\n"
        f"If you're interested in discussing how I can help solve your core challenges, "
        f"I'm available for an interview at your convenience."
    )

    # Enforce same project count rule
    exp_count = len(bullets)
    all_projects = config.get("projects", [])
    if exp_count >= 3:
        projects = []
    elif exp_count == 2:
        projects = all_projects[:1]
    elif exp_count == 1:
        projects = all_projects[:3]
    else:
        projects = all_projects

    # Heuristic extraction of company and position
    lines = [l.strip() for l in job_text.splitlines() if l.strip()]
    position = ""
    company = ""
    for line in lines[:20]:
        if not position and len(line) < 120 and not line.startswith("http"):
            position = line
        if not company:
            m = re.search(r'\bat\s+([A-Z][A-Za-z0-9&.\-]+(?:\s+[A-Z][A-Za-z0-9&.\-]+)*)', line)
            if m:
                company = m.group(1).strip()
        if company and position:
            break
    if not company:
        m = re.search(r'[Cc]ompany\s*[:]\s*([^\n]+)', job_text)
        if m:
            company = m.group(1).strip()

    return {
        "company": company,
        "position": position,
        "ats_keywords": keywords,
        "resume_bullets": bullets,
        "projects": projects,
        "summary": tailored_summary,
        "cover_letter_body": cover,
    }

def call_openrouter(prompt: str, model: str = "openai/gpt-4o-mini", temperature: float = 0.3) -> str:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY not set")
    client = openai.OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
    )
    return resp.choices[0].message.content or ""


def llm_call(prompt: str, provider: str, temperature: float = 0.3) -> str:
    if openai:
        return call_openrouter(prompt, temperature=temperature)
    raise RuntimeError("No LLM client available")


def build_prompts(job_text: str, config: dict) -> tuple[str, str, str]:
    """Build the 3-prompt pipeline strings."""
    # Prompt 1: extraction
    extract_prompt = (
        "You are an expert recruiter. Analyze the following job posting and extract:\n"
        "1. Company name (as a string)\n"
        "2. Position/job title (as a string)\n"
        "3. Required skills, tools, and technologies (as a JSON array of strings)\n"
        "4. Key responsibilities and problems the hire will solve (as a JSON array of strings)\n"
        "5. Seniority level (entry/mid/senior/lead)\n"
        "6. Domain/industry\n"
        "\nOutput ONLY valid JSON with keys: company, position, skills, responsibilities, seniority, domain.\n\n"
        "JOB POSTING:\n" + job_text[:8000]
    )

    # Prompt 2: resume tailoring
    config_bullets = json.dumps(config.get("experience", []), indent=2)
    config_projects = json.dumps(config.get("projects", []), indent=2)
    resume_prompt = (
        "You are a resume writer. Using the candidate's experience and projects below, tailor bullets for the job.\n"
        "Rules:\n"
        "- Do NOT invent experience. Only rephrase existing bullets.\n"
        "- Incorporate ATS keywords naturally.\n"
        "- Choose how many experience entries to include (1-3) based on relevance.\n"
        "- STRICT PROJECT COUNT RULE: The number of projects in your output MUST depend on how many experience entries are in your resume_bullets:\n"
        "  1 experience entry → exactly 2-3 projects\n"
        "  2 experience entries → exactly 1 project\n"
        "  3 experience entries → exactly 0 projects (empty list)\n"
        "- Select the most relevant 3-5 bullets per included job.\n"
        "- Write a tailored professional summary (1-2 sentences).\n"
        "\nOutput ONLY valid JSON with keys:\n"
        "  ats_keywords: list of strings\n"
        "  resume_bullets: list of {title, company, dates, bullets: list of strings}\n"
        "  summary: string\n"
        "  projects: list of {title, description, tools: list, knowledge: list} (optional)\n"
        "\nCANDIDATE EXPERIENCE:\n" + config_bullets + "\n\n"
        "CANDIDATE PROJECTS:\n" + config_projects + "\n\n"
        "JOB POSTING:\n" + job_text[:6000]
    )

    # Prompt 3: cover letter
    cover_prompt = (
        "You are a professional cover-letter writer. Write a cover letter body ONLY (no salutation, no header/date/signature block). "
        "for the candidate applying to this job.\n"
        "Tone: cordial, direct, problem-solving, contractor-adapted for full-time. "
        "Identify 2-3 core problems from the posting and match them with the candidate's experience. "
        "Show willingness to learn any gaps.\n"
        "Rules:\n"
        "- Do NOT invent experience.\n"
        "- Keep it to 3-4 short paragraphs.\n"
        "- End with a call to action (interview).\n"
        "\nOutput ONLY valid JSON with key: cover_letter_body (string).\n\n"
        "CANDIDATE SUMMARY:\n" + config.get("summary", "") + "\n\n"
        "CANDIDATE EXPERIENCE:\n" + config_bullets + "\n\n"
        "CANDIDATE PROJECTS:\n" + config_projects + "\n\n"
        "JOB POSTING:\n" + job_text[:6000]
    )

    return extract_prompt, resume_prompt, cover_prompt


def parse_json_block(text: str) -> dict:
    """Extract JSON from markdown code blocks or raw text."""
    # Try fenced code block
    m = re.search(r"```json\s*(.*?)```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    m = re.search(r"```\s*(.*?)```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # Try raw JSON
    text = text.strip()
    if text.startswith("{"):
        return json.loads(text)
    raise ValueError("No JSON found in LLM response")


def build_llm_tailoring(job_text: str, config: dict, provider: str) -> dict:
    extract_prompt, resume_prompt, cover_prompt = build_prompts(job_text, config)

    # Step 1: extraction (lower temp for facts)
    extract_raw = llm_call(extract_prompt, provider, temperature=0.2)
    extracted = parse_json_block(extract_raw)

    # Step 2: resume tailoring
    resume_raw = llm_call(resume_prompt, provider, temperature=0.4)
    resume_data = parse_json_block(resume_raw)

    # Enforce project count based on experience entries selected.
    # If the LLM explicitly returns [], fall back to config projects.
    exp_count = len(resume_data.get("resume_bullets", []))
    llm_projects = resume_data.get("projects")
    config_projects = config.get("projects", [])
    available = llm_projects if llm_projects is not None and len(llm_projects) > 0 else config_projects
    if exp_count >= 3:
        projects = []
    elif exp_count == 2:
        projects = available[:1]
    elif exp_count == 1:
        projects = available[:3]
    else:
        projects = []

    # Step 3: cover letter
    cover_raw = llm_call(cover_prompt, provider, temperature=0.5)
    cover_data = parse_json_block(cover_raw)

    # Merge
    return {
        "company": extracted.get("company", ""),
        "position": extracted.get("position", ""),
        "ats_keywords": resume_data.get("ats_keywords", []) + extracted.get("skills", []),
        "resume_bullets": resume_data.get("resume_bullets", []),
        "projects": projects,
        "summary": resume_data.get("summary", config.get("summary", "")),
        "cover_letter_body": cover_data.get("cover_letter_body", ""),
    }


def main():
    parser = argparse.ArgumentParser(description="Tailor resume and cover letter from job text.")
    parser.add_argument("--job", required=True, help="Path to scraped job text file")
    parser.add_argument("--config", required=True, help="Path to config.json")
    parser.add_argument("--out", required=True, help="Output tailored.json path")
    parser.add_argument("--provider", default=None, help="LLM provider override (openrouter)")
    args = parser.parse_args()

    env = load_env()
    os.environ.update(env)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    job_text = Path(args.job).read_text(encoding="utf-8")

    provider = args.provider or env.get("LLM_PROVIDER", "openrouter")
    has_key = bool(os.environ.get("OPENROUTER_API_KEY"))

    if has_key and openai:
        print(f"Using LLM provider: {provider}")
        result = build_llm_tailoring(job_text, config, provider)
    else:
        print("No LLM API key configured. Using heuristic fallback.")
        result = build_fallback_tailoring(job_text, config)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
