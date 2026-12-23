#!/usr/bin/env bash
# Check that a container image runs: the programs rolecrawl needs are there and built for the image's
# architecture, and Python starts cleanly. First, that each digest pinned in the Dockerfile and
# deploy/compose.yaml is an index, which covers every architecture, and not one architecture's image.
#
#   scripts/check_image.sh rolecrawl:local
#   DOCKER=podman scripts/check_image.sh rolecrawl:local
#
# The image runs as its own user, with no network and no Claude. Reading the digests needs the network.
# It lists every fault before it exits 1. publish-image.yml runs it on each image before the scan, and
# image.yml on a pull request that changes the image (docs/development/decisions/0017).
set -euo pipefail

if [ $# -ne 1 ]; then
    echo "Name one image: scripts/check_image.sh <image>" >&2
    exit 2
fi

docker=${DOCKER:-docker}
here=$(cd "$(dirname "$0")/.." && pwd)
pins=0
for image in $(grep -hoE '[a-z0-9./:-]+@sha256:[0-9a-f]{64}' "$here/Dockerfile" "$here/deploy/compose.yaml"); do
    # Podman needs Docker Hub's full name, and takes no tag beside a digest
    name=${image%%[:@]*}
    case $name in */*) ;; *) name=docker.io/library/$name ;; esac
    index=$("$docker" manifest inspect "$name@${image##*@}" 2>&1) || true
    case $index in
        *'"manifests"'*) ;;
        *)
            echo "FAIL: $image is not an index of every architecture, or could not be read" >&2
            pins=1
            ;;
    esac
done
[ "$pins" -eq 0 ] || exit 1

# The platform the image was built for. Its label says so even when its programs are another's.
platform=$("$docker" image inspect --format '{{.Architecture}}' "$1")

"$docker" run --rm --interactive --network none --entrypoint sh "$1" -s "$platform" <<'EOF'
failed=0
fault() {
    echo "FAIL: $1" >&2
    failed=1
}

for program in git chromium pdfinfo pdftotext node rolecrawl; do
    command -v "$program" >/dev/null || fault "$program is missing"
done

# The machine an ELF program is built for, from its header: 62 is x86-64 and 183 is ARM's AArch64
case $1 in
    amd64) machine=62 ;;
    arm64) machine=183 ;;
    *) machine=none ;;
esac
for program in python3 git node claude; do
    file=$(command -v "$program") || continue # claude is only in one of the two images
    built=$(od -An -tu2 -j18 -N2 "$(readlink -f "$file")" | tr -d ' ')
    [ "$built" = "$machine" ] || fault "$program is built for ELF machine $built, not for $1"
done

rolecrawl --help >/dev/null 2>&1 || fault "rolecrawl --help does not exit 0"

said=$(python3 -c pass 2>&1 >/dev/null) || fault "python3 -c pass does not exit 0"
[ -z "$said" ] || fault "python3 prints this on stderr at every start:
$said"

[ "$failed" -eq 0 ] && echo "The image runs: every program is there and fits its architecture, and Python starts cleanly."
exit "$failed"
EOF
