"""The one part of the build that pyproject.toml cannot state: a README whose links also work on PyPI.

PyPI shows the README on its own, where a link to docs/ has nothing to open. So the package's description
points those links at the release's tag on GitHub, and README.md stays as it is (decision 0025).
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

RELATIVE = r"(?![a-z][a-z0-9+.-]*:|[/#])"  # not a full address, nor a place on the same page


def description(readme: str, repository: str, version: str) -> str:
    """The README for PyPI: links and images at the version's tag, and anchors that PyPI's links find."""
    raw = repository.replace("https://github.com/", "https://raw.githubusercontent.com/")
    text = re.sub(rf"(!\[[^\]]*\]\(){RELATIVE}", rf"\g<1>{raw}/v{version}/", readme)
    text = re.sub(rf"(\]\(){RELATIVE}", rf"\g<1>{repository}/blob/v{version}/", text)
    # PyPI turns a link to #name into #user-content-name, but leaves a hand-written anchor's id alone.
    return re.sub(r'<a id="([^"]+)"></a>', r'<a id="\1"></a><a id="user-content-\1"></a>', text)


if __name__ == "__main__":  # as setuptools runs it; a test imports the function without setuptools
    from setuptools import setup

    here = Path(__file__).parent
    project = tomllib.loads((here / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    readme = (here / "README.md").read_text(encoding="utf-8")
    setup(
        long_description=description(readme, project["urls"]["Homepage"], project["version"]),
        long_description_content_type="text/markdown",
    )
