#!/bin/bash
# save_branch.sh DIR BRANCH MESSAGE: replaces BRANCH with a single commit holding DIR, so its history never grows.
set -e
cd "$1"
[ -f poll.log ] && tail -n 3000 poll.log > .p && mv .p poll.log
[ -d .git ] || { git init -q; git remote add origin "$(git -C "$GITHUB_WORKSPACE/main" remote get-url origin)"; git -C "$GITHUB_WORKSPACE/main" config --get-regexp '^http\..*extraheader' | while read k v; do git config "$k" "$v"; done; }
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git checkout -q --orphan "tmp-save-$(date +%s)-$RANDOM"
git add -A
git commit -q -m "$3 $(date -u +%Y-%m-%dT%H:%MZ)"
for i in 1 2 3; do git push -q -f origin HEAD:"$2" && exit 0; sleep 10; done
exit 1
