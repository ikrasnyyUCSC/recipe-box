#!/usr/bin/env bash
# Recreate this project's history as a standalone repo with one branch per agent:
#   main (starter) -> task-a (Agent A, shopping list) + task-b (Agent B, tag filter),
#   both merged -> task-c-scaling (generator-critic result) merged.
# Usage: bash evidence/make-branches.sh <path-to-original-starter> <new-repo-dir>
# where <path-to-original-starter> is a pristine copy of the course starter, e.g.:
#   git -C <course-repo> archive HEAD assignments/08-agent-orchestration/starter | tar -x -C /tmp/orig
set -euo pipefail
ORIG=$1; NEW=$2; HERE="$(cd "$(dirname "$0")/.." && pwd)"
cp -R "$ORIG" "$NEW" && cd "$NEW"
git init -q -b main && git add . && git commit -qm "Recipe Box starter"
git switch -qc task-a && git apply "$HERE/evidence/task-a-shopping-list.patch" && git add . && git commit -qm "Task 1: shopping list (Agent A, worktree)"
git switch -q main && git switch -qc task-b && git apply "$HERE/evidence/task-b-tag-filter.patch" && git add . && git commit -qm "Task 2: tag filter (Agent B, worktree)"
git switch -q main && git merge -q --no-ff task-a -m "Merge task-a" && git merge -q --no-ff task-b -m "Merge task-b"
git switch -qc task-c-scaling && git apply "$HERE/evidence/task-c-scaling.patch" && git add . && git commit -qm "Task 3: ingredient scaling (generator-critic, 3 rounds)"
git switch -q main && git merge -q --no-ff task-c-scaling -m "Merge task-c-scaling"
cp -R "$HERE/evidence" . && cp "$HERE/writeup.md" "$HERE/README.md" . && git add . && git commit -qm "Add writeup, README and evidence"
git log --oneline --graph
