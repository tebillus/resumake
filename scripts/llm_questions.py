#!/usr/bin/env python3
"""Answer a job-related question using LLM and available materials."""

import argparse
import json
import os
import sys
from pathlib import Path

# Allow sibling import of llm_tailor
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))
from llm_tailor import load_env, llm_call  # noqa: E402


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"Missing required file: {path}", file=sys.stderr)
        sys.exit(1)


def build_prompt(job_dir: Path, config_path: Path, question: str, max_words: int) -> str:
    job_raw = _read_text(job_dir / "job_raw.txt")
    cover = _read_text(job_dir / "coverletter.md")
    resume = _read_text(job_dir / "resume.md")
    config = _read_text(config_path)

    return (
        f"You are an expert career consultant. Using the following materials, answer the candidate's question.\n\n"
        f"JOB POSTING:\n{job_raw}\n\n"
        f"COVER LETTER:\n{cover}\n\n"
        f"RESUME:\n{resume}\n\n"
        f"CONFIG:\n{config}\n\n"
        f'QUESTION: "{question}"\n\n'
        f"Provide a concise answer in at most {max_words} words. "
        "Do not invent information not present in the materials. "
        "If nothing can be applied from the materials, use analogous information from the materials that fits what the question is looking for."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a job question using LLM.")
    parser.add_argument("--config", required=True, help="Path to root config.json")
    parser.add_argument("--dir", required=True, help="Path to job output directory")
    parser.add_argument("--question", required=True, help="The question to answer")
    parser.add_argument("--max-words", type=int, default=50, help="Maximum words in answer")
    parser.add_argument("--provider", default="openrouter", help="LLM provider")
    args = parser.parse_args()

    env = load_env()
    os.environ.update(env)

    job_dir = Path(args.dir)
    if not job_dir.is_dir():
        print(f"Not a directory: {job_dir}", file=sys.stderr)
        sys.exit(1)

    config_path = Path(args.config)
    prompt = build_prompt(job_dir, config_path, args.question, args.max_words)

    try:
        answer = llm_call(prompt, provider=args.provider, temperature=0.3)
    except RuntimeError as exc:
        print(f"LLM call failed: {exc}", file=sys.stderr)
        sys.exit(1)

    print(answer.strip())


if __name__ == "__main__":
    main()
