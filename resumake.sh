#!/usr/bin/env bash
set -euo pipefail

if [ "${DEBUG:-0}" -eq 1 ]; then
    set -x
fi

DATE=$(date +%Y-%m-%d)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATES_DIR="${SCRIPT_DIR}/templates"

SOURCE="${1:-}"
USER_COMPANY="${2:-}"

if [ -z "$SOURCE" ]; then
    echo "Usage: $0 <URL_or_FilePath> [CompanyName]"
    exit 1
fi

# Detect whether SOURCE is a local file or a URL
IS_FILE=0
if [ -f "$SOURCE" ]; then
    IS_FILE=1
fi

# ---------------------------------------------------------------------------
# Stage raw job text and derive name from content.
# ---------------------------------------------------------------------------
TMPDIR=$(mktemp -d)
trap 'rm -rf "$TMPDIR"' EXIT

if [ "$IS_FILE" -eq 0 ]; then
    uv run python "${SCRIPT_DIR}/scripts/scrape.py" "$SOURCE" \
        -o "$TMPDIR/job_raw.txt" \
        --meta-out "$TMPDIR/job_meta.json"
else
    cp "$SOURCE" "$TMPDIR/job_raw.txt"
fi

# ---------------------------------------------------------------------------
# Generate tailored content with LLM (into TMPDIR)
# ---------------------------------------------------------------------------
TAILORED_TMP="${TMPDIR}/tailored.json"
uv run python "${SCRIPT_DIR}/scripts/llm_tailor.py" \
    --config "${SCRIPT_DIR}/config.json" \
    --job "$TMPDIR/job_raw.txt" \
    --out "$TAILORED_TMP"

# ---------------------------------------------------------------------------
# Derive output folder name from extracted company + position
# ---------------------------------------------------------------------------
EXTRACTED_COMPANY=""
EXTRACTED_POSITION=""
if [ -f "$TAILORED_TMP" ]; then
    EXTRACTED_COMPANY=$(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(d.get('company',''))" "$TAILORED_TMP")
    EXTRACTED_POSITION=$(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(d.get('position',''))" "$TAILORED_TMP")
fi

SLUG=$(python3 -c "
import re, sys
company  = sys.argv[1].strip()
position = sys.argv[2].strip()
company  = re.sub(r'[^\w\s-]', '', company).strip().lower()
company  = re.sub(r'[-\s]+', '-', company)
position = re.sub(r'[^\w\s-]', '', position).strip().lower()
position = re.sub(r'[-\s]+', '-', position)
if company and position:
    print(f'{company}-{position}')
elif company:
    print(company)
elif position:
    print(position)
else:
    print('unknown-job')
" "$EXTRACTED_COMPANY" "$EXTRACTED_POSITION")

OUT_DIR="${SCRIPT_DIR}/output/${SLUG}/${DATE}"
mkdir -p "$OUT_DIR"

# Move temp artefacts into final directory
mv "$TMPDIR"/* "$OUT_DIR/"
trap - EXIT

JOB_RAW="${OUT_DIR}/job_raw.txt"
TAILORED="${OUT_DIR}/tailored.json"

# ---------------------------------------------------------------------------
# Render LaTeX / Markdown
# ---------------------------------------------------------------------------
COVER_COMPANY="${USER_COMPANY:-$EXTRACTED_COMPANY}"
[ -z "$COVER_COMPANY" ] && COVER_COMPANY="$SLUG"

uv run python "${SCRIPT_DIR}/scripts/md_to_tex.py" \
    --config "${SCRIPT_DIR}/config.json" \
    --tailored "$TAILORED" \
    --company "$COVER_COMPANY" \
    --out-dir "$OUT_DIR" \
    --date "$DATE"

# ---------------------------------------------------------------------------
# Build PDFs with tectonic
# ---------------------------------------------------------------------------
(
    cd "$OUT_DIR"
    tectonic resume.tex || true
    tectonic coverletter.tex || true
)

# Symlink latest
LATEST="${SCRIPT_DIR}/latest"
rm -f "$LATEST"
ln -s "$OUT_DIR" "$LATEST"

echo "Done! Output: $OUT_DIR"
