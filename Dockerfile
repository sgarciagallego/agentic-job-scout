# rolecrawl on a server: the daily run and the board watcher in one container, with no systemd.
# docs/deployment.md has the compose file and the folders it expects.
FROM python:3.13-slim-trixie

# chromium prints CVs and letters to PDF, poppler-utils counts their pages, and nodejs runs the
# optional prose check. Versions follow Debian's security updates: rebuild to pick them up.
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium poppler-utils nodejs \
    && rm -rf /var/lib/apt/lists/*

# The same user and group IDs as the person who owns the mounted folders, so files written to
# the vault belong to them. Override at build time if yours aren't 1000.
ARG UID=1000
ARG GID=1000
RUN groupadd --gid "$GID" rolecrawl && useradd --uid "$UID" --gid "$GID" --create-home rolecrawl

WORKDIR /opt/rolecrawl
COPY pyproject.toml README.md LICENCE ./
COPY src ./src
RUN pip install --no-cache-dir '.[api]'

# Optional: the Claude Code CLI, for claude_backend = "claude-code" on a Claude subscription
# (CLAUDE_CODE_OAUTH_TOKEN, made by `claude setup-token`). Left out by default, for the API backend.
ARG CLAUDE_CODE=0
RUN if [ "$CLAUDE_CODE" = "1" ]; then \
        apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
        && rm -rf /var/lib/apt/lists/*; \
    fi

USER rolecrawl
RUN if [ "$CLAUDE_CODE" = "1" ]; then curl -fsSL https://claude.ai/install.sh | bash; fi
ENV PYTHONUNBUFFERED=1 \
    PATH=/home/rolecrawl/.local/bin:$PATH \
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
