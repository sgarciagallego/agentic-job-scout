"""The one part of the build that pyproject.toml cannot state: a README whose links also work on PyPI.

PyPI shows the README on its own, where a link to docs/ has nothing to open. So the package's description
points those links at the release's tag on GitHub, and README.md stays as it is (decision 0025). It reads
the links of Markdown and those of the HTML that a centred layout needs (decision 0060).
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

RELATIVE = r"(?![a-z][a-z0-9+.-]*:|[/#])"  # not a full address, nor a place on the same page
TAG = re.compile(r"""<[a-z](?:"[^"]*"|'[^']*'|[^'">])*>""", re.I)
CODE = re.compile(r"(^ *```.*?^ *```|`[^`\n]+`)", re.M | re.S)
ADDRESS = re.compile(r"""(\s(href|src|srcset)=)(["'])(.*?)\3""", re.I | re.S)


def description(readme: str, repository: str, version: str) -> str:
    """The README for PyPI: links and images at the version's tag, and anchors that PyPI's links find."""
    raw = repository.replace("https://github.com/", "https://raw.githubusercontent.com/")
    text = re.sub(rf"(!\[[^\]]*\]\(){RELATIVE}", rf"\g<1>{raw}/v{version}/", readme)
    text = re.sub(rf"(\]\(){RELATIVE}", rf"\g<1>{repository}/blob/v{version}/", text)

    def in_html(found: re.Match[str]) -> str:
        start, name, quote, value = found.groups()
        base = f"{repository}/blob/v{version}/" if name.lower() == "href" else f"{raw}/v{version}/"
        # srcset can hold several, each with a size after it, and a comma between that needs no space after it
        each = r"(^\s*|,\s+|\s[\d.]+[wx]\s*,\s*)" if name.lower() == "srcset" else "(^)"
        return start + quote + re.sub(rf"{each}{RELATIVE}(?=\S)", rf"\g<1>{base}", value) + quote

    parts = CODE.split(text)  # every second one is code, which shows its addresses as they are written
    parts[::2] = [TAG.sub(lambda tag: ADDRESS.sub(in_html, tag[0]), part) for part in parts[::2]]
    text = "".join(parts)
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
