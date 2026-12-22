#!/usr/bin/env bash
# Check that a container image runs: the programs rolecrawl needs are there, and Python starts cleanly.
#
#   scripts/check_image.sh rolecrawl:local
#   DOCKER=podman scripts/check_image.sh rolecrawl:local
#
# It runs as the image's own user, with no network and no Claude, and lists every fault before it
# exits 1. publish-image.yml runs it on each image before the scan, and image.yml on a pull request
# that changes the image (docs/development/decisions/0017).
set -euo pipefail

if [ $# -ne 1 ]; then
    echo "Name one image: scripts/check_image.sh <image>" >&2
    exit 2
fi

"${DOCKER:-docker}" run --rm --interactive --network none --entrypoint sh "$1" -s <<'EOF'
failed=0
fault() {
    echo "FAIL: $1" >&2
    failed=1
}

for program in git chromium pdfinfo pdftotext node rolecrawl; do
    command -v "$program" >/dev/null || fault "$program is missing"
done

rolecrawl --help >/dev/null 2>&1 || fault "rolecrawl --help does not exit 0"

said=$(python3 -c pass 2>&1 >/dev/null) || fault "python3 -c pass does not exit 0"
[ -z "$said" ] || fault "python3 prints this on stderr at every start:
$said"

[ "$failed" -eq 0 ] && echo "The image runs: every program is there, and Python starts cleanly."
exit "$failed"
EOF
