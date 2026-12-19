#!/bin/sh
# Publishes the working repository to the public one (19 Dec 2026): every branch and the whole history, with only the
# folder of marketing drafts (marketing/) left out. The rewrite is deterministic, so each run moves the public branches
# forward without rewriting what is already there. Run from anywhere with push access to both:
#   sh deploy/publish-public.sh [private-url] [public-url]
set -e
SRC=${1:-https://github.com/olisig22/landnam.git}
DST=${2:-https://github.com/olisig22/landnam-world.git}
T=$(mktemp -d)
git clone -q --mirror "$SRC" "$T/r.git"
cd "$T/r.git"
git filter-repo --force --invert-paths --path marketing/ >/dev/null
[ -z "$(git rev-list --all --objects | grep ' marketing/' || true)" ] || { echo "marketing still present, nothing pushed"; exit 1; }
git push -q --mirror "$DST"
echo "published: $(git rev-parse --short main) ($(git branch | wc -l) branches)"
rm -rf "$T"
