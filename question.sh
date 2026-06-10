#!/usr/bin/env bash
set -euo pipefail

if [ "${DEBUG:-0}" -eq 1 ]; then
    set -x
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

QUESTION="${1:-}"
WORD_LIMIT="${2:-}"
JOB_DIR="${3:-${SCRIPT_DIR}/latest}"

if [ -z "$QUESTION" ]; then
    echo "Usage: $0 \"<question>\" <word_limit> [job-dir]" >&2
    exit 1
fi

if [ -z "$WORD_LIMIT" ]; then
    echo "Usage: $0 \"<question>\" <word_limit> [job-dir]" >&2
    exit 1
fi

if [ ! -d "$JOB_DIR" ]; then
    echo "Job directory not found: $JOB_DIR" >&2
    exit 1
fi

for f in job_raw.txt coverletter.md resume.md; do
    if [ ! -f "${JOB_DIR}/${f}" ]; then
        echo "Missing required file: ${JOB_DIR}/${f}" >&2
        exit 1
    fi
done

uv run python "${SCRIPT_DIR}/scripts/llm_questions.py" \
    --config "${SCRIPT_DIR}/config.json" \
    --dir "$JOB_DIR" \
    --question "$QUESTION" \
    --max-words "$WORD_LIMIT"
