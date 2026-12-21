"""Install the Claude Code CLI into the image from its pinned npm package, checked against a pinned SHA-512.

Run by the Dockerfile when CLAUDE_CODE=1. The version and the hashes are build arguments there.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import tarfile
import urllib.request
from pathlib import Path

arch = {"amd64": "x64", "arm64": "arm64"}[os.environ.get("TARGETARCH") or "amd64"]
want = os.environ["CLAUDE_CODE_SHA512_AMD64" if arch == "x64" else "CLAUDE_CODE_SHA512_ARM64"]
version = os.environ["CLAUDE_CODE_VERSION"]
url = f"https://registry.npmjs.org/@anthropic-ai/claude-code-linux-{arch}/-/claude-code-linux-{arch}-{version}.tgz"
data = urllib.request.urlopen(url, timeout=300).read()
if base64.b64encode(hashlib.sha512(data).digest()).decode() != want:
    raise SystemExit(f"claude-code-linux-{arch} {version} doesn't match its pinned SHA-512: not installed")
target = Path("/usr/local/bin/claude")
with tarfile.open(fileobj=io.BytesIO(data)) as tar:
    binary = tar.extractfile(tar.getmember("package/claude"))
    if binary is None:
        raise SystemExit("the package has no claude binary: not installed")
    target.write_bytes(binary.read())
target.chmod(0o755)
