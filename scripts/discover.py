#!/usr/bin/env python3
"""Discover new job postings via DuckDuckGo and emit a raw-finding file."""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

try:
    from ddgs import DDGS
except ImportError:
    DDGS = None  # type: ignore[misc,assignment]

_BASE = Path(__file__).resolve().parent.parent
JOBSFOUND = _BASE / "jobsfound.json"
LEGACY = _BASE / "already-found.md"
OUTDIR = _BASE

QUERIES = [
    # Toronto (largest market – broad keywords)
    "embedded software developer Toronto",
    "DevOps engineer Toronto",
    "production engineering software Toronto",
    "site reliability engineer Toronto",
    "software engineer Toronto",
    # Hamilton / Burlington / Oakville (mid-range market)
    "software developer Hamilton Ontario",
    "embedded engineer Burlington Ontario",
    "DevOps Hamilton Ontario",
    "software engineer Oakville Ontario",
    # Mississauga (strong tech corridor)
    "software developer Mississauga",
    "embedded engineer Mississauga",
    # Grimsby (home base – tighter radius)
    "software developer Grimsby Ontario",
    "remote software engineer Ontario",
    # Canada-wide remote / specialized
    "FPGA engineer Canada remote",
    "computer vision engineer hiring Canada",
    "audio software developer remote Canada",
    "platform engineer remote Canada",
    "sysadmin contract Ontario",
    "nonprofit IT infrastructure paid",
]

# Tokens that indicate a generic job board / aggregator / informational page rather
# than a specific company posting. Any result whose cleaned company name contains one
# of these tokens is dropped.
_SKIP_TOKENS = frozenset({
    "indeed", "linkedin", "glassdoor", "simplyhired", "ziprecruiter",
    "monster", "dice", "careerbuilder", "jobbank", "wikipedia", "coursera",
    "reddit", "workopolis", "theladders", "upwork", "freelancer",
    "jooble", "remoteok", "weworkremotely", "nodesk", "welcometothejungle",
    "builtin", "builtintoronto", "builtinaustin", "builtinnyc", "builtinchicago",
    "talentlab", "catsone", "agencypartners", "reontel", "svrglobal",
    "dailyremote", "designproautomation", "crecentech",
    "soundlister", "theaudioprogrammer", "startup", "recruitingfromscratch",
    "scalacode", "techrepublic", "bebee", "jobgether", "forum", "juce",
    "audio", "job", "jobs", "career", "careers", "jobsearch", "jobboard",
    "seek", "neuvoo", "talent", "hiring", "talent.io", "stackoverflow",
    "quora", "medium", "wikibooks", "w3schools", "geeksforgeeks",
    "tutorialspoint", "udemy", "edx", "codecademy", "ibm", "scienceinsights",
    "jobbankgc", "spacecrew", "levels", "ismysalarygood", "wono",
    "tryremote", "workingnomads", "remotejobs", "adecco", "netsuite",
    "nonprofitpro", "momentivesoftware", "rallyup", "bankingcrowded",
    "servicenow", "techsoup", "microsoft", "findcanadianjob", "listingsca",
    "meetanengineer", "thebesttoronto", "qaltivate", "itprofiles",
    "tangentia", "realworkfromanywhere", "youtube", "vimeo", "tiktok",
    "instagram", "facebook", "twitter", "pinterest", "snapchat", "workhoppers",
    "fiverr", "guru", "toptal", "peopleperhour", "flexjobs", "gig", "gigs",
    "meetup", "eventbrite", "blogger", "wordpress", "substack",
    "ycombinator", "news", "blog", "article", "bing", "capterra",
    "newsroom", "audionewsroom", "alphavima", "remoterocketship",
    "grokipedia", "designrush", "4dayweek", "randstad", "jobrapido",
    "procomservices", "hirify", "clutch", "goodfirms",
    "salaryexpert", "fyple", "locanto", "cylex", "jobsca",
    "remoteai", "jaabz", "jobfaircanada", "teksystems", "kovasys",
    "recruitment", "recrutement", "jobfair",
    "wellfound", "eluta", "ebra", "meetaprogrammer", "softwarehamilton",
    "techimply", "jobijoba", "sortlist", "npifund", "g2",
    "webinmarketing", "jpdelatorre", "remote",
    "techjobs",
    "communitech", "ontariotechu", "applytojobs", "nascenture",
    "cryptojobslist", "grantstation",
    "techiejobs", "embedded", "adzuna", "recharity",
})

_JOB_KEYWORDS = frozenset({
    "engineer", "developer", "manager", "architect", "analyst", "specialist",
    "coordinator", "intern", "jobs", "career", "hiring", "open", "role",
    "position", "opportunity", "remote", "contract", "full-time", "part-time",
    "head", "lead", "principal", "staff", "senior", "junior", "entry",
    "graduate", "associate", "director", "scientist", "designer", "programmer",
    "devops", "administrator", "sre", "reliability", "security",
    "data", "machine", "learning", "ai", "ml", "cloud", "infrastructure",
    "network", "embedded", "fpga", "hardware", "firmware", "software",
    "systems", "platform", "product", "qa", "automation", "consultant",
})
# Ontario cities to keep (ordered by proximity preference; Grimsby is home base)
_ONTARIO_CITIES = frozenset({
    "grimsby", "hamilton", "burlington", "oakville",
    "mississauga", "toronto", "ontario", "canada",
})
# Generic markers that indicate a location-agnostic remote posting
_REMOTE_MARKERS = frozenset({"remote", "work from home", "wfh"})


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


def _should_skip_company(company: str) -> bool:
    low = clean_name(company).lower()
    tokens = set(re.split(r"[^a-zA-Z0-9]+", low))
    if bool(tokens & _SKIP_TOKENS):
        return True
    # Fallback: catch concatenated tokens (e.g. "stackitrecruitment" contains "recruitment")
    for token in _SKIP_TOKENS:
        if len(token) >= 6 and token in low:
            return True
    return False


def _should_skip_title(title: str) -> bool:
    low = title.lower()
    if low.startswith((
        "what ", "how ", "why ", "when ", "where ", "who ",
        "is ", "are ", "can ", "do ", "does ", "did ",
    )):
        return True
    for phrase in (
        "day in the life", "interview questions", "salary guide",
        "career advice", "resume tips", "cover letter",
        "importance of", "future of", "create ", "the future",
        "blog post", "support forum", "tip article", "how to",
        "guide to", "best practices", "case study", "white paper",
        "newsletter", "podcast", "webinar", "meet the team",
        "about us", "our story", "company profile", "global leader",
        "vertical market", "shapes engineering", "ai that",
        "infrastructure strategy", "grant program", "capacity building",
        "nonprofit infrastructure", "it infrastructure",
        "salaries", "development services", "top outsourcing",
        "companies in", "jobs in", "hiring now", "i like to",
        "salary in", "job offers", "job market", "local search",
        "job fair", "jobs available", "custom software development",
        "services", "reviews", "top 10", "training", "certification",
        "software development company",
    ):
        if phrase in low:
            return True
    # Reject if it looks like a product/service pitch rather than a job
    # Reject aggregator listing pages: e.g. "46 Administrator Jobs", "250+ Remote Jobs"
    if re.search(r"\b\d+\+?\s+\w+\s+jobs\b", low):
        return True
    if any(x in low for x in (": global ", ": leading ", "market leader", "shapes ")):
        return True
    return False


def _should_skip_href(href: str) -> bool:
    low = href.lower()
    if "/wiki/" in low:
        return True
    if "youtube.com/watch" in low or "youtu.be/" in low:
        return True
    if "coursera.org" in low:
        return True
    if "stackoverflow.com" in low or ".stackexchange.com" in low:
        return True
    if "serverfault.com" in low:
        return True
    if "reddit.com" in low or "quora.com" in low:
        return True
    if "medium.com" in low:
        return True
    if "engineerboards.com" in low or "producelikeapro.com" in low:
        return True
    if "designrush.com" in low or "4dayweek.io" in low:
        return True
    if "randstad.ca" in low or "jobrapido.com" in low:
        return True
    if "techimply.com" in low or "sortlist.com" in low:
        return True
    if "g2.com" in low or "webinmarketing.com" in low:
        return True
    if "remote.com" in low:
        return True
    if ".pdf" in low:
        return True
    for noise in (
        "/terms", "/privacy", "/about", "/blog/tag/", "/category/",
        "/blog/", "/articles/", "/news/", "/resources/",
        "/support/", "/forum/", "/community/", "/case-studies/",
        "/products/", "/services/", "/solutions/",
        "/non-profit-infrastructure", "/capacity-building/",
        "/all-jobs/", "/job-postings/", "/author/", "preview_course", "preview_program",
    ):
        if noise in low:
            return True
    return False


def _title_has_job_kw(title: str) -> bool:
    tokens = set(re.split(r"[^a-zA-Z0-9]+", title.lower()))
    return bool(tokens & _JOB_KEYWORDS)

def is_greenhouse_link(href: str) -> bool:
    low = href.lower()
    return "job-boards.greenhouse.io" in low or "gh_jid=" in low

def guess_company(title: str, href: str) -> str:
    p = urlparse(href)
    netloc = p.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = p.path.strip("/").split("/")

    # Greenhouse
    if "greenhouse.io" in netloc:
        if netloc in ("job-boards.greenhouse.io", "boards.greenhouse.io") and path:
            return path[0]
        part = netloc.split(".")[0]
        if part not in ("job-boards", "boards", "www"):
            return part

    # Workable
    if "workable.com" in netloc and path:
        return path[0]

    # Wellfound / AngelList
    if "wellfound.com" in netloc and len(path) >= 2 and path[0] == "company":
        return path[1]

    # Lever
    if "lever.co" in netloc and path:
        return path[0]
    # Generic /companies/<name>/ path (Wellfound, UofT job board, etc.)
    if len(path) >= 2 and path[0] == "companies":
        return path[1]

    # Drop common prefixes
    for prefix in ("jobs.", "careers.", "work.", "app.", "apply."):
        if netloc.startswith(prefix):
            return netloc[len(prefix) :]

    # Generic domain fallback
    domain = netloc.split(":")[0]
    base = ".".join(domain.split(".")[:-1]) if "." in domain else domain
    if base:
        return base

    # Title heuristics
    for sep in (" - ", " | ", " at ", " @ "):
        if sep in title:
            return title.split(sep)[-1].strip()

    return title.strip()


def _extract_location(title: str) -> str:
    """Return a city/region string if title matches the Ontario whitelist."""
    low = title.lower()
    found = []
    for city in ("grimsby", "hamilton", "burlington", "oakville", "mississauga", "toronto"):
        if city in low:
            found.append(city.title())
    if not found:
        if "ontario" in low:
            found.append("Ontario")
            found.append("Canada/Remote")
    return ", ".join(found) if found else ""
def search(*, max_results: int = 10, greenhouse_only: bool = False) -> list[tuple[str, str, str, str, str]]:
    """Return list of (company, title, href, date, location) for new results."""
    exclude = from_json(JOBSFOUND) | from_md(LEGACY)
    exclude_norm = {name.lower() for name in exclude}
    seen_hrefs: set[str] = set()
    results: list[tuple[str, str, str, str, str]] = []
    today = datetime.now().strftime("%Y-%m-%d")
    if DDGS is None:
        sys.exit("ddgs not installed. Run: uv pip install ddgs")
    with DDGS() as ddgs:
        for q in QUERIES:
            try:
                for r in ddgs.text(
                    q, max_results=max_results, timelimit="w", region="ca-en"
                ):
                    href = r.get("href", "")
                    title = r.get("title", "")
                    if not href or not title:
                        continue
                    if _should_skip_href(href):
                        continue
                    if not _title_has_job_kw(title):
                        continue
                    if _should_skip_title(title):
                        continue
                    if greenhouse_only and not is_greenhouse_link(href):
                        continue
                    if href in seen_hrefs:
                        continue
                    company = guess_company(title, href)
                    if not company or _should_skip_company(company):
                        continue
                    if clean_name(company).lower() in exclude_norm:
                        continue
                    location = _extract_location(title)
                    seen_hrefs.add(href)
                    results.append((company, title, href, today, location))
            except Exception as exc:
                print(f"DDGS error for query {q!r}: {exc}", file=sys.stderr)
                continue
    return results
def write_txt(results: list[tuple[str, str, str, str, str]], out: Path | None = None) -> Path:
    if out is None:
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M")
        out = OUTDIR / f"discover-{timestamp}.txt"
    blocks = []
    for company, title, href, date, location in results:
        block = (
            f"**{company}**\n"
            f"Roles/postings found: {title}\n"
            f"Careers: {href}\n"
            f"Date: {date}\n"
            f"Location: {location}"
        )
        blocks.append(block)
    out.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Web-search discovery for job postings.")
    p.add_argument("--max-results", type=int, default=10, help="Results per query")
    p.add_argument("--output", type=Path, default=None, help="Explicit output path")
    p.add_argument("--greenhouse-only", action="store_true", help="Only return Greenhouse job board links")
    args = p.parse_args()
    results = search(max_results=args.max_results, greenhouse_only=args.greenhouse_only)

    if not results:
        print("No new results found.", file=sys.stderr)
        sys.exit(0)

    out = write_txt(results, out=args.output)
    print(out)


if __name__ == "__main__":
    main()
