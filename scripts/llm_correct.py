#!/usr/bin/env python3
"""Apply a correction to existing tailored.json via LLM."""

import argparse
import json
import os
import sys
from pathlib import Path

# Allow sibling import of llm_tailor
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))
from llm_tailor import load_env, llm_call, parse_json_block  # noqa: E402


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"Missing required file: {path}", file=sys.stderr)
        sys.exit(1)


def build_correction_prompt(tailored: dict, job_raw: str, correction: str) -> str:
    tailored_json = json.dumps(tailored, indent=2, ensure_ascii=False)
    return (
        "You are an expert resume editor. A candidate wants to refine their existing tailored job application.\n\n"
        f"EXISTING TAILORED DATA:\n{tailored_json}\n\n"
        f"ORIGINAL JOB POSTING:\n{job_raw}\n\n"
        f"CORRECTION REQUEST:\n{correction}\n\n"
        "Please update the tailored data to incorporate this correction.\n"
        "Rules:\n"
        "- Do NOT invent experience not already present in the candidate's materials.\n"
        "- Adjust the appropriate fields (ats_keywords, resume_bullets, summary, cover_letter_body, projects, etc.) to reflect the correction.\n"
        "- Preserve the existing structure and keys.\n"
        "- Return ONLY valid JSON with keys: company, position, ats_keywords, resume_bullets, projects, summary, cover_letter_body.\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply correction to tailored.json via LLM.")
    parser.add_argument("--config", required=True, help="Path to root config.json")
    parser.add_argument("--dir", required=True, help="Path to job output directory")
    parser.add_argument("--correction", required=True, help="Correction text")
    parser.add_argument("--provider", default="openrouter", help="LLM provider")
    args = parser.parse_args()

    env = load_env()
    os.environ.update(env)

    job_dir = Path(args.dir)
    if not job_dir.is_dir():
        print(f"Not a directory: {job_dir}", file=sys.stderr)
        sys.exit(1)

    tailored_path = job_dir / "tailored.json"
    job_raw_path = job_dir / "job_raw.txt"

    tailored = json.loads(_read_text(tailored_path))
    job_raw = _read_text(job_raw_path)

    prompt = build_correction_prompt(tailored, job_raw, args.correction)

    try:
        raw = llm_call(prompt, provider=args.provider, temperature=0.3)
    except RuntimeError as exc:
        print(f"LLM call failed: {exc}", file=sys.stderr)
        sys.exit(1)

    try:
        updated = parse_json_block(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Failed to parse LLM response as JSON: {exc}", file=sys.stderr)
        sys.exit(1)

    # Ensure critical keys exist by falling back to existing values
    for key in ("company", "position", "ats_keywords", "resume_bullets", "projects", "summary", "cover_letter_body"):
        if key not in updated:
            updated[key] = tailored.get(key, "" if key in ("company", "position", "summary", "cover_letter_body") else [])

    tailored_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Updated {tailored_path}")


if __name__ == "__main__":
    main()
