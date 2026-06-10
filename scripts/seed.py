#!/usr/bin/env python3
"""Build EXCLUDE list for jos search. (rov skill adaptation)"""
import json
import re
from pathlib import Path

_BASE = Path(__file__).resolve().parent.parent
JOBSFOUND = _BASE / "jobsfound.json"
LEGACY = _BASE / "already-found.md"

QUERIES = [
    "embedded software developer Toronto",
    "FPGA engineer Canada remote",
    "computer vision engineer hiring",
    "audio software developer remote",
    "DevOps engineer Toronto",
    "sysadmin contract Ontario",
    "platform engineer remote Canada",
    "production engineering software Toronto",
    "site reliability engineer Toronto",
    "nonprofit IT infrastructure paid",
]


def clean_name(name: str) -> str:
    return name.strip().rstrip("\\").strip().strip("*").strip()


def from_json(path: Path) -> set[str]:
    if not path.exists():
        return set()
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {clean_name(e["company"]) for e in data if e.get("company")}
    if isinstance(data, dict) and "entries" in data:
        return {clean_name(e["company"]) for e in data["entries"] if e.get("company")}
    return set()


def from_md(path: Path) -> set[str]:
    if not path.exists():
        return set()
    names = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.search(r"\*\*(.+?)\*\*", line)
        if m:
            names.add(clean_name(m.group(1)))
    return names


def main():
    import argparse

    p = argparse.ArgumentParser(description="Build jos EXCLUDE list.")
    p.parse_args()

    exclude = from_json(JOBSFOUND) | from_md(LEGACY)
    print(f"# EXCLUDE ({len(exclude)} companies)\n")
    for name in sorted(exclude):
        print(f"- {name}")
    print(f"\n# {len(QUERIES)} suggested queries\n")
    for q in QUERIES:
        print(f"- {q}")


if __name__ == "__main__":
    main()
