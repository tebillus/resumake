#!/usr/bin/env python3
from pathlib import Path
"""Scrape job postings from URLs or copy local files."""
import argparse
import json
import re
import subprocess  # noqa: S404
import sys

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Cache-Control": "max-age=0",
}


def _fetch_with_requests(url: str) -> str:
    resp = requests.get(url, headers=BROWSER_HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.text


def _fetch_with_curl(url: str) -> str:
    cmd = [
        "curl",
        "-s",
        "-L",
        "--http1.1",
        "-A", USER_AGENT,
        "-H", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "-H", "Accept-Language: en-US,en;q=0.5",
        "-H", "DNT: 1",
        "-H", "Connection: keep-alive",
        "-H", "Upgrade-Insecure-Requests: 1",
        "-H", "Sec-Fetch-Dest: document",
        "-H", "Sec-Fetch-Mode: navigate",
        "-H", "Sec-Fetch-Site: none",
        "-H", "Sec-Fetch-User: ?1",
        url,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)  # noqa: S603
    if result.returncode != 0:
        raise RuntimeError(f"curl failed (exit {result.returncode}): {result.stderr}")
    return result.stdout


def fetch_html(url: str) -> str:
    try:
        return _fetch_with_requests(url)
    except (requests.HTTPError, requests.RequestException) as exc:
        status = getattr(exc.response, "status_code", None)
        if status == 403:
            print(f"requests got 403, falling back to curl for {url}", file=sys.stderr)
            return _fetch_with_curl(url)
        raise


def extract_metadata(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    title = ""
    company = ""

    # 1. JSON-LD JobPosting
    for script in soup.find_all("script", type="application/ld+json"):
        data = None
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        if data.get("@type") == "JobPosting" or (
            isinstance(data.get("@type"), list) and "JobPosting" in data["@type"]
        ):
            title = data.get("title", title)
            # company may be under hiringOrganization
            org = data.get("hiringOrganization") or {}
            if isinstance(org, dict):
                company = org.get("name", company)
            # or under employer
            employer = data.get("employer") or {}
            if isinstance(employer, dict):
                company = employer.get("name", company)
            break

    # 2. Open Graph meta tags
    if not title:
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"]
    if not company:
        og_site = soup.find("meta", property="og:site_name")
        if og_site and og_site.get("content"):
            company = og_site["content"]

    # 3. <title> tag cleanup
    if not title:
        if soup.title and soup.title.string:
            title = re.sub(r"\s*\-\s*.*$", "", soup.title.string.strip())

    # 4. Indeed-specific h1 heuristic
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)

    return {"title": title.strip(), "company": company.strip()}


def main():
    parser = argparse.ArgumentParser(description="Scrape job posting.")
    parser.add_argument("source", help="URL or file path")
    parser.add_argument("-o", "--output", required=True, help="Output text file path")
    parser.add_argument("--meta-out", default=None, help="Optional JSON metadata output")
    args = parser.parse_args()

    source = args.source
    if source.startswith("http://") or source.startswith("https://"):
        html = fetch_html(source)
        soup = BeautifulSoup(html, "html.parser")

        # Extract visible text
        for script in soup(["script", "style"]):
            script.decompose()
        text = soup.get_text(separator="\n")
        lines = (line.strip() for line in text.splitlines())
        cleaned = "\n".join(line for line in lines if line)

        if args.meta_out:
            meta = extract_metadata(html)
            Path(args.meta_out).write_text(json.dumps(meta), encoding="utf-8")
    else:
        cleaned = Path(source).read_text(encoding="utf-8")

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(cleaned, encoding="utf-8")


if __name__ == "__main__":
    main()
