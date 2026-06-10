 Only use if called directly

 Smart Remote Job Search Plan

 Goal

 Search for job postings similar to the 86+ jobs already in output/, prioritizing remote roles and accepting hybrid as backup. Target locations: Grimsby, Hamilton, Burlington, Oakville,
 Mississauga, Toronto.

 Key Findings from Output Analysis

 - 81 jobs with extractable data in output/*/tailored.json
 - Role clusters: Software General (42), Data/ML/AI (10), DevOps/SRE/Platform (8), Fullstack (8), Backend (5), Embedded/Hardware (3), Frontend (2), Security (1)
 - Profile: C/Bash/Python/JS, Verilog/FPGA, ffmpeg/media, embedded STM32, full-stack experience

 Approach (Recommended)

 User requested the search be performed directly in this conversation (not via script changes), because existing scripts use an older LLM under the hood. Seniority tracking is intentionally
 omitted.

 ### 1. Formulate Queries

 Based on output analysis + user profile, search for:
 - Software Engineer remote Canada
 - Software Developer remote Ontario / Toronto / Mississauga / Hamilton
 - Fullstack Developer remote Canada
 - Backend Engineer remote Toronto
 - Data/ML Engineer remote Canada
 - DevOps / SRE / Platform Engineer remote Ontario
 - Embedded / FPGA / Hardware Engineer remote Canada
 - AI Engineer remote Canada
 - Audio / Computer Vision Developer remote
 - Hybrid variants of the above for Toronto, Mississauga, Hamilton, Burlington, Oakville

 ### 2. Execute Web Search

 Use web_search with role- and location-specific queries.

 ### 3. Page Scrape & Verify

 Use browser to visit specific posting pages and confirm:
 - Remote / Hybrid / On-site status
 - Actual location (city/province)
 - Whether it matches the user's skill profile

 ### 4. Filter & Prioritize

 - Priority 1: Explicitly remote roles anywhere
 - Priority 2: Hybrid roles in target cities
 - Priority 3: On-site roles in target cities
 - Exclude any company already in jobsfound.json

 ### 5. Present Results

 Summarize findings in conversation with: company, title, location, remote/hybrid status, URL.

 Critical Files to Read (no modifications)

 - output/*/tailored.json — already analyzed
 - jobsfound.json — used for deduplication filtering

 Verification

 - Results are fresh (use recency: week filter where possible)
 - No overlap with existing jobsfound.json entries
 - Remote jobs listed first, hybrid second, local third

 Put these findings into a new file jobsfound-[YYYY-MM-DD-hh-mm].json with the following template:

 [
  {
   "company": "",
   "position": "",
   "site": "",
   "date": "",
   "location": "",
   "salary": "",
   "status": "",
   "priority": /*1, 2, 3*/,
   "notes": ""
  }
  ...
 ]

 Look at jobsfound-2026-06-05.json for reference.
