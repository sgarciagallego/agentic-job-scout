# rolecrawl on a server: the daily run and the board watcher in one container, with no systemd.
# docs/deployment.md has the compose file and the folders it expects.
# Pinned to a digest so a rebuild gets the same base until Dependabot proposes a new one. It is the digest of the
# tag's index, which lists every architecture. One architecture's own digest would put its programs in every image.
FROM python:3.13-slim-trixie@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

# The licences are SPDX's: rolecrawl's own, then a LicenseRef- for the rest, as each program here keeps its own
# licence. publish-image.yml gives each published image its label (docs/deployment.md, Licences in the image).
LABEL org.opencontainers.image.title="rolecrawl" \
      org.opencontainers.image.description="Finds job adverts that fit you, tracks them in Obsidian and drafts the applications you choose" \
      org.opencontainers.image.source="https://github.com/sgarciagallego/rolecrawl" \
      org.opencontainers.image.licenses="MIT AND LicenseRef-bundled-software"

# chromium prints CVs and letters to PDF, with fonts-liberation for one that asks for Arial or Times, as a desktop
# has. poppler-utils counts their pages, nodejs runs the optional
# prose check, and git downloads the employer registry that `discover` reads. Versions follow
# Debian's security updates: rebuild to pick them up.
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium fonts-liberation poppler-utils nodejs git \
    && rm -rf /var/lib/apt/lists/*

# The same user and group IDs as the person who owns the mounted folders, so files written to
# the vault belong to them. Override at build time if yours aren't 1000.
ARG UID=1000
ARG GID=1000
RUN groupadd --gid "$GID" rolecrawl && useradd --uid "$UID" --gid "$GID" --create-home rolecrawl

WORKDIR /opt/rolecrawl
COPY pyproject.toml setup.py README.md LICENCE ./
COPY requirements/image.txt ./requirements/image.txt
COPY src ./src
# The api extra's packages and setuptools, each file checked against its hash in requirements/image.txt
# (made by scripts/lock_requirements.py, kept current by Dependabot). Then rolecrawl itself, built with
# that setuptools: pip can't hash a local folder, and an isolated build would fetch setuptools unchecked.
# Once rolecrawl is installed, pip and the packaging tools it carries are removed: nothing runs them,
# and their own vendored copies of libraries would otherwise ship, and need patching, with the image.
# pip removes setuptools by its own record of what it installed, so no file of it is left to break
# Python's start, as distutils-precedence.pth would. ensurepip is part of Python, not a package, so it is deleted by name.
RUN pip install --no-cache-dir --require-hashes --only-binary :all: -r requirements/image.txt \
    && pip install --no-cache-dir --no-deps --no-build-isolation . \
    && pip uninstall --yes setuptools pip \
    && rm -rf /usr/local/lib/python3.13/ensurepip

# Optional: the Claude Code CLI, for claude_backend = "claude-code" on a Claude subscription
# (CLAUDE_CODE_OAUTH_TOKEN, made by `claude setup-token`). Left out by default, for the API backend.
# It's the published npm package for this platform at a pinned version, checked against the
# SHA-512 the npm registry publishes for it before it's unpacked. To move to a newer version, set
# CLAUDE_CODE_VERSION and both hashes from:
#   npm view @anthropic-ai/claude-code-linux-x64@<version> dist.integrity
#   npm view @anthropic-ai/claude-code-linux-arm64@<version> dist.integrity
ARG CLAUDE_CODE=0
ARG CLAUDE_CODE_VERSION=2.1.353
ARG CLAUDE_CODE_SHA512_AMD64=LLVrbo5J4D4//6I7dIgjByiWa11cKTS4Urj61LyE454PR8oa4jnp9xmDXqTihZ9qd6tvGhVaxwHvUBsM2htqcg==
ARG CLAUDE_CODE_SHA512_ARM64=iMeS4NTdjNypoqMUR+m/trI72QFVaFtNxKO6WsOHksDU3K+YLNBc759A3dxiz5qfIAxsplElfzlqMQc+GU7qnQ==
ARG TARGETARCH
COPY deploy/install-claude-code.py /tmp/install-claude-code.py
RUN if [ "$CLAUDE_CODE" = "1" ]; then python3 /tmp/install-claude-code.py; fi && rm /tmp/install-claude-code.py

USER rolecrawl
ENV PYTHONUNBUFFERED=1 \
    XDG_CONFIG_HOME=/config \
    XDG_DATA_HOME=/data/share \
    XDG_STATE_HOME=/data/state \
    XDG_CACHE_HOME=/data/cache
WORKDIR /home/rolecrawl

# Healthy while the watcher has looked at the board in the last two minutes.
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python3", "-c", "import os,sys,time; sys.exit(time.time() - os.path.getmtime('/data/state/rolecrawl/logs/watch.alive') > 120)"]

ENTRYPOINT ["rolecrawl"]
CMD ["watch", "--runs"]
