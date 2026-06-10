#!/usr/bin/env python3
"""Append new jos entries to jobsfound.json. (alred skill adaptation)"""
import argparse
import json
from pathlib import Path

_BASE = Path(__file__).resolve().parent.parent
JOBSFOUND = _BASE / "jobsfound.json"


def clean_name(name: str) -> str:
    return name.strip().rstrip("\\").strip().strip("*").strip()


def _key(e: dict) -> str:
    """Dedup key: company + position (so one company can have multiple roles)."""
    company = clean_name(e.get("company", "")).lower()
    position = e.get("position", "").lower().strip()
    return f"{company}::{position}"

def main():
    p = argparse.ArgumentParser(description="Append jos search JSON to jobsfound.json")
    p.add_argument("search_json", type=Path, help="jos-search-*.json file")
    args = p.parse_args()
    if not JOBSFOUND.exists():
        JOBSFOUND.write_text("[]\n", encoding="utf-8")
    existing = json.loads(JOBSFOUND.read_text(encoding="utf-8"))
    if not isinstance(existing, list):
        raise SystemExit("jobsfound.json must contain a JSON list")
    new = json.loads(args.search_json.read_text(encoding="utf-8"))
    if not isinstance(new, list):
        raise SystemExit("search file must contain a JSON list")
    existing_map = {_key(e): e for e in existing}
    added = []
    merged = []
    skipped = []
    for e in new:
        name = clean_name(e.get("company", ""))
        if not name:
            continue
        k = _key(e)
        if k in existing_map:
            old = existing_map[k]
            # Merge new fields into existing if the old value is empty
            changed = False
            for field in ("date", "location", "site"):
                if not old.get(field) and e.get(field):
                    old[field] = e[field]
                    changed = True
            if changed:
                merged.append(name)
            else:
                skipped.append(name)
        else:
            existing_map[k] = e
            added.append(e)
    # Rebuild the list from the map to preserve existing + new in one pass
    existing[:] = list(existing_map.values())
    JOBSFOUND.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    print(f"Processed {len(new)} | New {len(added)} | Merged {len(merged)} | Skipped {len(skipped)} | Total {len(existing)}")
    if added:
        print("Added companies:")
        for a in added:
            site = a.get("site", "")
            loc = a.get("location", "")
            if site and loc:
                print(f"  - {a['company']}  ({loc})  ({site})")
            elif site:
                print(f"  - {a['company']}  ({site})")
            else:
                print(f"  - {a['company']}")



if __name__ == "__main__":
    main()
