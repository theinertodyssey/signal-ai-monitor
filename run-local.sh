#!/bin/sh
set -eu
cd "$(dirname "$0")"
unset OPENAI_API_KEY
export ANALYST_URL=http://127.0.0.1:11434/v1/chat/completions
export MODEL="${MODEL:-granite4.2:3b}"
export CALL_LIMIT="${CALL_LIMIT:-600}"
export BATCH_SIZE="${BATCH_SIZE:-8}"
exec python3 app.py "$@"
