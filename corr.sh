#!/usr/bin/env bash
set -euo pipefail

if [ "${DEBUG:-0}" -eq 1 ]; then
    set -x
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------------------------------------------------------------------------
# Validate args
# ---------------------------------------------------------------------------
CORRECTION_ARG="${1:-}"
DIR="${2:-${SCRIPT_DIR}/latest}"
if [ -z "$CORRECTION_ARG" ]; then
    echo "Usage: $0 <correction_text|corrections.txt> [job_output_dir]" >&2
    echo "  If job_output_dir is omitted, '${SCRIPT_DIR}/latest' is used." >&2
    exit 1
fi
if [ ! -d "$DIR" ]; then
    echo "Directory does not exist: $DIR" >&2
    exit 1
fi
# Resolve symlinks so basename works for date extraction
DIR="$(cd "$DIR" && pwd)"
if [ ! -f "$DIR/job_raw.txt" ] || [ ! -f "$DIR/tailored.json" ]; then
    echo "Directory missing required files (job_raw.txt and/or tailored.json): $DIR" >&2
    exit 1
fi

# ---------------------------------------------------------------------------
# Read correction text (from file if it exists, otherwise use inline)
# ---------------------------------------------------------------------------
if [ -f "$CORRECTION_ARG" ]; then
    CORRECTION_TEXT=$(cat "$CORRECTION_ARG")
else
    CORRECTION_TEXT="$CORRECTION_ARG"
fi

# ---------------------------------------------------------------------------
# Derive date from directory basename if it looks like YYYY-MM-DD,
# otherwise use today's date.
# ---------------------------------------------------------------------------
BASENAME=$(basename "$DIR")
if [[ "$BASENAME" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
    DATE="$BASENAME"
else
    DATE=$(date +%Y-%m-%d)
fi

# ---------------------------------------------------------------------------
uv run python "${SCRIPT_DIR}/scripts/llm_correct.py" \
    --config "${SCRIPT_DIR}/config.json" \
    --dir "$DIR" \
    --correction="$CORRECTION_TEXT"

# ---------------------------------------------------------------------------
# Extract company from updated tailored.json for cover letter
# ---------------------------------------------------------------------------
COMPANY=$(python3 -c "
import json, sys
path = sys.argv[1]
with open(path, 'r', encoding='utf-8') as f:
    data = json.load(f)
print(data.get('company', ''))
" "${DIR}/tailored.json")

# ---------------------------------------------------------------------------
# Re-render LaTeX / Markdown
# ---------------------------------------------------------------------------
uv run python "${SCRIPT_DIR}/scripts/md_to_tex.py" \
    --config "${SCRIPT_DIR}/config.json" \
    --tailored "${DIR}/tailored.json" \
    --company "$COMPANY" \
    --out-dir "$DIR" \
    --date "$DATE"

# ---------------------------------------------------------------------------
# Rebuild PDFs
# ---------------------------------------------------------------------------
(
    cd "$DIR"
    tectonic resume.tex || true
    tectonic coverletter.tex || true
)

echo "Done! Updated: $DIR"
