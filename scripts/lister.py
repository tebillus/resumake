#!/usr/bin/env python3
"""Parse raw jos search findings into JSON. (lister skill adaptation)"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

_BASE = Path(__file__).resolve().parent.parent
JOBSFOUND = _BASE / "jobsfound.json"


def clean_name(name: str) -> str:
    return name.strip().rstrip("\\").strip().strip("*").strip()


def _urls(lines: list[str]) -> list[str]:
    return re.findall(r'https?://[^\s<>"|]+', "\n".join(lines), re.IGNORECASE)


def _bare_domain(line: str) -> str:
    for token in line.replace("|", " ").split():
        if "." in token and re.search(r'[a-zA-Z0-9-]+\.[a-zA-Z]+', token):
            token = token.strip(".,;")
            return f"https://{token}"
    return ""


def extract_company(block: str) -> str:
    lines = [l.strip() for l in block.splitlines() if l.strip()]
    for line in lines:
        if line.startswith("###"):
            return clean_name(line.lstrip("#").strip())
        if line.startswith("**") and line.endswith("**"):
            return clean_name(line.strip("*"))
        if not line.startswith("-") and not any(line.lower().startswith(k) for k in ("website:", "location:", "contact:", "roles", "notes", "careers:")):
            if "**" in line:
                parts = re.findall(r"\*\*(.+?)\*\*", line)
                if parts:
                    return clean_name(parts[0])
            return clean_name(line)
    return ""


def extract_site(block: str) -> str:
    careers = re.search(r"[Cc]areers?\s*[:;]\s*(.+?)(?:\n|$)", block)
    if careers:
        line = careers.group(1).strip()
        urls = _urls([line])
        if urls:
            return urls[0]
        bare = _bare_domain(line)
        if bare:
            return bare

    urls = _urls([block])
    for url in urls:
        low = url.lower()
        if any(k in low for k in ["career", "job", "work", "apply", "recruit", "greenhouse", "lever", "workable", "wellfound", "indeed", "jobs"]):
            return url
    if urls:
        return urls[0]
    return ""


def _clean_position(pos: str) -> str:
    for marker in [" for ", " at ", " with ", " ($", ". ", ", "]:
        idx = pos.find(marker)
        if idx != -1 and idx > 5:
            pos = pos[:idx]
            break
    return pos.strip().rstrip(".")


def extract_position(block: str) -> str:
    m = re.search(r"(?:Roles?[/.]\s*postings found[:;])\s*(.+?)(?:\n|$)", block, re.IGNORECASE)
    if m:
        pos = m.group(1).strip().rstrip(".")
        if pos and len(pos) > 2:
            return pos

    patterns = [
        r"(?:openings|roles)\s*[:;]\s*(.+?)(?:\.\s|\n|$)",
        r"(?:Hiring|Seeking|Looking for)\s+(?:an?\s+)?(.+?)(?:\s+at\s+|\s+with\s+|\.\s|\n[^A-Za-z]|$)",
        r"(?:job title|position|role)\s*[:;]\s*(.+?)(?:\n|$)",
    ]
    for pat in patterns:
        m = re.search(pat, block, re.IGNORECASE)
        if m:
            pos = m.group(1).strip().rstrip(".")
            if pos and len(pos) > 2:
                return _clean_position(pos)
    return ""


def _is_noise(name: str) -> bool:
    low = name.lower()
    return low in ("company", "#", "---", "", "name") or "markdown" in low

# Reuse rejection logic from discover.py so it stays in one place
try:
    from scripts.discover import (
        _should_skip_company,
        _should_skip_href,
        _should_skip_title,
        _title_has_job_kw,
        is_greenhouse_link,
    )
except ImportError:
    from discover import (
        _should_skip_company,
        _should_skip_href,
        _should_skip_title,
        _title_has_job_kw,
        is_greenhouse_link,
    )
def extract_date(block: str) -> str:
    m = re.search(r"[Dd]ate\s*[:;]\s*(.+?)(?:\n|$)", block)
    return m.group(1).strip() if m else ""
def extract_location(block: str) -> str:
    m = re.search(r"[Ll]ocation\s*[:;]\s*(.+?)(?:\n|$)", block)
    if m:
        return m.group(1).strip()
    # Fallback: scan the whole block for Ontario city names
    low = block.lower()
    found = []
    for city in ("grimsby", "hamilton", "burlington", "oakville", "mississauga", "toronto"):
        if city in low:
            found.append(city.title())
    if not found:
        if "ontario" in low:
            found.append("Ontario")
        elif "canada" in low or "remote" in low:
            found.append("Canada/Remote")
    return ", ".join(found) if found else ""


def raw_blocks(text: str) -> list[str]:
    blocks = re.split(r"\n-{3,}\n|\n\n+", text.strip())
    out = [b.strip() for b in blocks if b.strip()]
    return out if out else [text.strip()]


def parse_entries(text: str) -> list[dict]:
    results = []
    for block in raw_blocks(text):
        company = extract_company(block)
        if not company or _is_noise(company):
            continue
        site = extract_site(block)
        position = extract_position(block)
        if not position:
            careers_match = re.search(r"[Cc]areers?\s*[:;]\s*(.+?)(?:\n|$)", block)
            if careers_match:
                careers_line = careers_match.group(1).strip()
                if careers_line.startswith("http"):
                    position = "see careers"
                elif "search" in careers_line.lower() or "/" not in careers_line:
                    position = "see site"
        if not position:
            position = "see site"
        position = position.split("\n")[0].strip()
        # Reject non-job URLs and titles even for manual .txt drops
        if site and _should_skip_href(site):
            continue
        if not _title_has_job_kw(position):
            # Be lenient if the raw position field is just "see site/careers"
            if position not in ("see site", "see careers"):
                continue
        if _should_skip_title(position):
            continue
        date = extract_date(block)
        location = extract_location(block)
        results.append({"company": company, "position": position, "site": site, "date": date, "location": location})
    return results


def load_exclude() -> set[str]:
    s = set()
    if JOBSFOUND.exists():
        data = json.loads(JOBSFOUND.read_text(encoding="utf-8"))
        if isinstance(data, list):
            s = {e["company"].lower() for e in data if e.get("company")}
    return s


def main():
    p = argparse.ArgumentParser(description="Parse raw jos findings to JSON.")
    p.add_argument("--in-file", "-i", default="-", help="Raw text file (or stdin)")
    p.add_argument("--out-dir", "-o", default=str(_BASE / "output"), help="Output directory")
    p.add_argument("--greenhouse-only", action="store_true", help="Only keep Greenhouse job board links")
    args = p.parse_args()
    raw = sys.stdin.read() if args.in_file == "-" else Path(args.in_file).read_text(encoding="utf-8")
    entries = parse_entries(raw)
    if args.greenhouse_only:
        entries = [e for e in entries if is_greenhouse_link(e.get("site", ""))]
    exclude = load_exclude()

    out_entries = []
    skipped = []
    for e in entries:
        if e["company"].lower() in exclude:
            skipped.append(e["company"])
        else:
            out_entries.append(e)
            exclude.add(e["company"].lower())

    ts = datetime.now().strftime("%Y-%m-%d-%H-%M")
    out_path = Path(args.out_dir) / f"jos-search-{ts}.json"
    out_path.write_text(json.dumps(out_entries, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(out_entries)} entries to {out_path}")
    if skipped:
        print(f"Skipped {len(skipped)} duplicates: {', '.join(skipped)}")


if __name__ == "__main__":
    main()
