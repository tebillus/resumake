#!/usr/bin/env python3
"""Render markdown and LaTeX from config + tailored data."""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader


def render_markdown_resume(config: dict, tailored: dict) -> str:
    lines = [
        f"# {config['name']}",
        f"",
        f"{config['contact']['location']} | {config['contact']['phone']} | {config['contact']['email']}",
    ]
    if config["contact"].get("website"):
        lines.append(config["contact"]["website"])
    if config["contact"].get("github"):
        lines.append(config["contact"]["github"])
    lines.append("")

    if tailored.get("summary"):
        lines.extend(["## Summary", tailored["summary"], ""])

    lines.extend(["## Education", ""])
    for edu in config.get("education", []):
        degree = edu.get("degree", "")
        inst = edu.get("institution", "")
        dates = edu.get("dates", "")
        lines.append(f"- **{inst}** — {degree}  {dates}")
    lines.append("")

    lines.extend(["## Experience", ""])
    for job in tailored.get("resume_bullets", []):
        lines.append(f"### {job.get('title', '')} | {job.get('company', '')}  {job.get('dates', '')}")
        for bullet in job.get("bullets", []):
            lines.append(f"- {bullet}")
        lines.append("")

    projects = tailored.get("projects", [])
    if projects:
        lines.extend(["## Projects", ""])
        for proj in projects:
            lines.append(f"### {proj.get('title', '')}")
            if proj.get('description'):
                lines.append(f"{proj['description']}")
            if proj.get('tools'):
                lines.append(f"- **Tools:** {', '.join(proj['tools'])}")
            if proj.get('knowledge'):
                lines.append(f"- **Knowledge:** {', '.join(proj['knowledge'])}")
            lines.append("")

    lines.extend(["## Technical Skills", ""])
    skills = config.get("skills", {})
    for category, items in skills.items():
        if items:
            lines.append(f"- **{category.title()}:** {', '.join(items)}")
    if tailored.get("ats_keywords"):
        lines.append(f"- **Keywords:** {', '.join(tailored['ats_keywords'])}")
    lines.append("")

    return "\n".join(lines)


def render_markdown_coverletter(config: dict, tailored: dict, company_name: str, dt: str) -> str:
    recipient = "[Hiring Manager]"
    lines = [
        f"{dt}",
        f"",
        f"{recipient}",
        f"{company_name}",
        f"",
        f"Dear Hiring Manager,",
        f"",
        tailored.get("cover_letter_body", ""),
        f"",
        f"Sincerely,",
        f"",
        f"{config['name']}",
        f"{config['contact']['phone']}",
        f"{config['contact']['email']}",
    ]
    if config["contact"].get("website"):
        lines.append(config["contact"]["website"])
    return "\n".join(lines)


def _latex_escape(s: str) -> str:
    if not isinstance(s, str):
        return str(s)
    return (
        s.replace("\\", "\\textbackslash{}")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("$", "\\$")
        .replace("&", "\\&")
        .replace("#", "\\#")
        .replace("_", "\\_")
        .replace("~", "\\textasciitilde{}")
        .replace("^", "\\textasciicircum{}")
        .replace("%", "\\%")
    )

def render_tex(template_dir: Path, template_name: str, context: dict) -> str:
    env = Environment(loader=FileSystemLoader(str(template_dir)), trim_blocks=True, lstrip_blocks=True)
    env.filters["latex_escape"] = _latex_escape
    template = env.get_template(template_name)
    return template.render(**context)


def main():
    parser = argparse.ArgumentParser(description="Generate .md and .tex outputs.")
    parser.add_argument("--config", required=True, help="Path to config.json")
    parser.add_argument("--tailored", required=True, help="Path to tailored.json")
    parser.add_argument("--company", default="", help="Company name")
    parser.add_argument("--out-dir", required=True, help="Output directory")
    parser.add_argument("--date", default=date.today().isoformat(), help="Date string")
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    tailored = json.loads(Path(args.tailored).read_text(encoding="utf-8"))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Markdown
    (out_dir / "resume.md").write_text(render_markdown_resume(config, tailored), encoding="utf-8")
    (out_dir / "coverletter.md").write_text(
        render_markdown_coverletter(config, tailored, args.company, args.date), encoding="utf-8"
    )

    # LaTeX via Jinja2
    template_dir = Path(__file__).resolve().parent.parent / "templates"
    ctx = {
        "name": config["name"],
        "contact": config["contact"],
        "education": config.get("education", []),
        "summary": tailored.get("summary", config.get("summary", "")),
        "resume_bullets": tailored.get("resume_bullets", []),
        "skills": config.get("skills", {}),
        "ats_keywords": tailored.get("ats_keywords", []),
        "projects": tailored.get("projects", []),
        "date": args.date,
        "company_name": args.company,
        "cover_letter_body": tailored.get("cover_letter_body", ""),
        "recipient_name": "",
    }

    (out_dir / "resume.tex").write_text(render_tex(template_dir, "resume.tex.j2", ctx), encoding="utf-8")
    (out_dir / "coverletter.tex").write_text(render_tex(template_dir, "coverletter.tex.j2", ctx), encoding="utf-8")

    print(f"Wrote .md and .tex files to {out_dir}")


if __name__ == "__main__":
    main()
