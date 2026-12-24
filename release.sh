#!/usr/bin/env bash
# Publish one tested Git commit. Build only tracked files plus verified encoder weights.
set -euo pipefail
cd "$(dirname "$0")"
test "$(git branch --show-current)" = main
git diff --quiet && git diff --cached --quiet || { echo "Commit tracked edits first"; exit 1; }
python3 fetch_model.py
python3 -m unittest
commit=$(git rev-parse HEAD)
git -c credential.helper='!gh auth git-credential' push origin "$commit:refs/heads/main"
test "$(git -c credential.helper='!gh auth git-credential' ls-remote origin refs/heads/main | cut -f1)" = "$commit"
stage=$(mktemp -d)
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$stage"' EXIT
git archive "$commit" | tar -x -C "$stage"
mkdir -p "$stage/.vercel"
cp .vercel/project.json "$stage/.vercel/"
cp -r weights "$stage/"
cd "$stage"
vercel deploy --prod --yes --meta "signalCommit=$commit"
vercel schedules invoke signal-hourly --json
