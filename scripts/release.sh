#!/bin/bash
# Publishes every catalog change merged into main since the last release, with one signature.
# Run it on your own machine: the private key never leaves it.
#
#   scripts/release.sh            branch, build, sign, push and open the release pull request
#   scripts/release.sh --no-pr    ...but stop after pushing the branch
#
# It makes catalog-release/<date> from origin/main, builds site/ from generate.py, signs
# site/v1/manifest.json, verifies the signature, commits site/ and opens a pull request that
# lists the generate.py commits since the last release. Merging it deploys to GitHub Pages and
# the apps pick it up. It stops if main is already released (site/ up to date and signed) or
# if you have uncommitted changes. See docs/signing.md.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"
open_pr=1

fail() { echo "error: $*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --no-pr) open_pr=0 ;;
        -h|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) fail "unknown option '$arg' (try --help)" ;;
    esac
done

[ -z "$(git status --porcelain --untracked-files=no)" ] \
    || fail "uncommitted changes; commit or stash them first"
"$PYTHON" -c "import cryptography" 2>/dev/null \
    || fail "needs the 'cryptography' package: make install-deps"
if [ "$open_pr" = 1 ]; then
    command -v gh >/dev/null || fail "needs the GitHub CLI (gh) to open the pull request; or pass --no-pr"
fi

echo "==> fetching origin/main"
git fetch --no-tags origin +refs/heads/main:refs/remotes/origin/main

start="$(git symbolic-ref --short -q HEAD || git rev-parse HEAD)"
branch="catalog-release/$(date +%Y-%m-%d)"
n=2
while git show-ref --quiet "refs/heads/$branch" || git ls-remote --exit-code --heads origin "$branch" >/dev/null; do
    branch="catalog-release/$(date +%Y-%m-%d)-$n"; n=$((n + 1))
done

git switch -q -c "$branch" origin/main
# Leave you on a release branch only once something worth keeping is on it.
abandon() { git checkout -q -- . && git switch -q "$start" && git branch -q -D "$branch"; }

if "$PYTHON" -m catalog.build --check >/dev/null 2>&1 \
        && "$PYTHON" -m catalog.sign verify >/dev/null 2>&1; then
    abandon
    echo "main is already released (site/ is up to date and signed); nothing to do"
    exit 0
fi

echo "==> building site/"
"$PYTHON" -m catalog.build || { abandon; fail "the catalog on main doesn't build; fix it in a pull request first"; }

echo "==> signing"
"$PYTHON" -m catalog.sign sign || { abandon; exit 1; }

echo "==> verifying"
"$PYTHON" -m catalog.sign verify || { abandon; fail "the signature doesn't verify against keys/trusted.txt"; }

version="$("$PYTHON" -c 'import json; print(json.load(open("site/v1/manifest.json"))["contentVersion"])')"
git add -- site
git commit -q -m "catalog: release $version"
echo "committed: $(git log --oneline -1)"

echo "==> pushing $branch"
git push -q -u origin "$branch"

if [ "$open_pr" = 1 ]; then
    echo "==> opening the pull request"
    last="$(git log -1 --format=%H origin/main -- site/v1/manifest.json.sig)"
    changes="$(git log --no-merges --format='- %s' ${last:+"$last..origin/main"} -- generate.py catalog | head -50)"
    gh pr create --base main --head "$branch" --title "catalog: release $version" --body "Signs and publishes the catalog changes merged since the last release.

${changes:-"- (no catalog commits found since the last release)"}

Merge this to deploy: GitHub Pages serves it, and apps accept it only because it is signed by a key they trust."
fi
echo "released $version on $branch"
