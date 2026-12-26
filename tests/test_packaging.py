"""Tests for pyproject.toml: what the wheel carries and what it says about itself."""

from __future__ import annotations

import importlib.util
import os
import re
import struct
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from rolecrawl import files, saved_files, ui

from .support import posix_only


class Packaging(unittest.TestCase):
    """A wheel carries every file the code reads from the package, so pip install works without a clone."""

    def test_classifiers_list_the_pythons_ci_tests(self) -> None:
        project = files.read_toml(files.ROOT / "pyproject.toml")["project"]
        listed = {
            c.rsplit(" ", 1)[1]
            for c in project["classifiers"]
            if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c)
        }
        ci = (files.ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        matrix = re.search(r"python: \[(.*)\]", ci)
        assert matrix, "ci.yml has no python matrix"
        tested = set(re.findall(r'"(3\.\d+)"', matrix[1]))
        self.assertEqual(listed, tested)
        self.assertEqual(project["requires-python"], f">={min(tested, key=lambda v: int(v.split('.')[1]))}")

    def test_classifiers_name_one_operating_system_for_each_system_ci_runs_on(self) -> None:
        # The Python check above reads the first `python: [...]` in ci.yml, which stays
        # the Linux test job's; this one reads every job's runner.
        project = files.read_toml(files.ROOT / "pyproject.toml")["project"]
        listed = sorted(c for c in project["classifiers"] if c.startswith("Operating System ::"))
        ci = (files.ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        runners = set(re.findall(r"runs-on: ([\w-]+)", ci))
        for matrix in re.findall(r"^\s+os: \[(.*)\]", ci, re.MULTILINE):
            runners |= {name.strip() for name in matrix.split(",")}
        systems = {
            "ubuntu": "Operating System :: POSIX :: Linux",
            "macos": "Operating System :: MacOS",
            "windows": "Operating System :: Microsoft :: Windows",
        }
        self.assertEqual(listed, sorted({systems[r.split("-")[0]] for r in runners}))

    def test_package_data_covers_every_shipped_file(self) -> None:
        import fnmatch

        patterns = tomllib.loads((saved_files.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"][
            "setuptools"
        ]["package-data"]
        shipped = [
            p.relative_to(files.SHIPPED).as_posix()
            for p in files.SHIPPED.rglob("*")
            if p.is_file() and p.suffix not in (".py", ".pyc") and "__pycache__" not in p.parts
        ]
        missing = [f for f in shipped if not any(fnmatch.fnmatch(f, pat) for pat in patterns["rolecrawl"])]
        self.assertEqual(missing, [])


class AddressesOfTheDocs(unittest.TestCase):
    """pip, pipx and uv install no docs/, so what a person reads gives a page's web address, or files.page()."""

    # A page of docs/ by its path alone. Its web address has the path too, after "blob/main/".
    BARE = re.compile(r"(?<!blob/main/)\bdocs/[\w/-]+\.md")

    def test_no_message_or_shipped_file_names_a_page_that_an_installed_copy_lacks(self) -> None:
        from .test_documentation import shipped_messages

        read = shipped_messages()
        for path in sorted(files.SHIPPED.rglob("*")):  # the settings template, the schema and the lists you can copy
            if path.suffix in (".toml", ".json", ".css"):
                lines = path.read_text(encoding="utf-8").splitlines()
                read += [(path.relative_to(files.SHIPPED).as_posix(), n, text) for n, text in enumerate(lines, 1)]
        self.assertIn("config.example.toml", {where for where, _, _ in read})
        found = [(where, line, self.BARE.findall(text)) for where, line, text in read if self.BARE.search(text)]
        self.assertEqual(found, [], "give its web address, or files.page() in a message")

    def test_each_web_address_in_the_settings_template_is_whole_and_on_one_line(self) -> None:
        template = (files.SHIPPED / "config.example.toml").read_text(encoding="utf-8")
        for address in (
            "configuration.md",
            "configuration.md#word-lists",
            "configuration.md#checks-on-your-cv-and-cover-letter",
            "your-cv.md",
        ):
            with self.subTest(address):
                self.assertIn(f"# {ui.PAGES}{address}\n", template)

    def test_the_check_finds_a_bare_page_and_spares_its_web_address(self) -> None:
        self.assertTrue(self.BARE.search("See docs/configuration.md."))
        self.assertFalse(self.BARE.search(f"See {ui.PAGES}configuration.md."))


def description(readme: str, version: str = "1.2.3") -> str:
    """What setup.py makes of a README."""
    spec = importlib.util.spec_from_file_location("rolecrawl_setup", files.ROOT / "setup.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return str(module.description(readme, "https://github.com/o/r", version))


class DescriptionOnPyPI(unittest.TestCase):
    """The package's description is the README, with links that open on pypi.org (decision 0025)."""

    readme = (files.ROOT / "README.md").read_text(encoding="utf-8")

    def test_no_relative_link_or_image_is_left(self) -> None:
        # Every way Markdown and HTML can give an address, so a README that starts using another is caught here.
        address = (
            r"""\]\(\s*<?([^)\s>]+)|^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)|\b(?:href|src|srcset)\s*=\s*["']?([^"'\s>]+)"""
        )
        found = ["".join(m) for m in re.findall(address, description(self.readme), re.MULTILINE | re.IGNORECASE)]
        self.assertTrue(found)
        self.assertEqual([a for a in found if not a.startswith(("https://", "#"))], [])

    # Markdown allows both, but setup.py would put its address before the bracket or the space.
    UNREAD = re.compile(r"\]\((?:<|\s)")
    # An image whose alt text may itself hold brackets, which setup.py would take for a link.
    IMAGE = re.compile(r"!\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(([^)\s]+)")

    def test_the_readme_uses_no_form_of_link_that_setup_py_cannot_read(self) -> None:
        self.assertNotRegex(self.readme, self.UNREAD)
        for form in ("[a](<docs/x y.md>)", "[a]( docs/x.md)", "[a](\ndocs/x.md)"):
            with self.subTest(form):
                self.assertRegex(form, self.UNREAD)

    def test_no_image_is_given_the_address_of_a_page(self) -> None:
        # A blob address is GitHub's page about the file. Only the raw one is the picture.
        made = description(self.readme)
        images = self.IMAGE.findall(made) + re.findall(r'\b(?:src|srcset)="([^"]+)"', made)
        self.assertTrue(images)
        self.assertEqual([i for i in images if "/blob/" in i], [])
        self.assertEqual(
            self.IMAGE.findall(description("![a](docs/a.png)")),
            ["https://raw.githubusercontent.com/o/r/v1.2.3/docs/a.png"],
        )
        self.assertIn("/blob/", self.IMAGE.findall(description("![a [b]](docs/a.png)"))[0])  # the check sees the fault

    def test_a_link_opens_the_file_at_the_tag_of_the_version_built(self) -> None:
        made = description("[a](docs/x.md#part) [b](LICENCE)", "5.0.1")
        blob = "https://github.com/o/r/blob/v5.0.1"
        self.assertEqual(made, f"[a]({blob}/docs/x.md#part) [b]({blob}/LICENCE)")

    def test_an_image_comes_from_the_raw_address_even_inside_a_link(self) -> None:
        made = description("[![a](docs/a.png)](docs/x.md)")
        raw, blob = "https://raw.githubusercontent.com/o/r/v1.2.3", "https://github.com/o/r/blob/v1.2.3"
        self.assertEqual(made, f"[![a]({raw}/docs/a.png)]({blob}/docs/x.md)")

    def test_full_addresses_and_links_within_the_page_stay(self) -> None:
        text = "[a](https://example.com/x) [b](mailto:a@example.com) [c](#quick-start)"
        self.assertEqual(description(text), text)

    def test_html_gets_the_same_addresses_as_markdown(self) -> None:
        raw, blob = "https://raw.githubusercontent.com/o/r/v1.2.3", "https://github.com/o/r/blob/v1.2.3"
        for html, made in (
            ('<a href="docs/x.md#part">x</a>', f'<a href="{blob}/docs/x.md#part">x</a>'),
            ('<img alt="1 > 0" src="docs/a.svg" width="9">', f'<img alt="1 > 0" src="{raw}/docs/a.svg" width="9">'),
            ("<IMG SRC='docs/a.svg'>", f"<IMG SRC='{raw}/docs/a.svg'>"),
            ('<img\n  src="docs/a.svg">', f'<img\n  src="{raw}/docs/a.svg">'),
            ('<source srcset="docs/a.svg">', f'<source srcset="{raw}/docs/a.svg">'),
            (
                '<img srcset="docs/a.png 1x, https://example.com/b.png 2x, docs/c.png 3x">',
                f'<img srcset="{raw}/docs/a.png 1x, https://example.com/b.png 2x, {raw}/docs/c.png 3x">',
            ),
        ):
            with self.subTest(html):
                self.assertEqual(description(html), made)

    def test_a_srcset_with_no_space_after_its_comma_is_read_whole(self) -> None:
        raw = "https://raw.githubusercontent.com/o/r/v1.2.3"
        made = description('<img srcset="docs/a.png 1x,docs/b.png 2x">')
        self.assertEqual(made, f'<img srcset="{raw}/docs/a.png 1x,{raw}/docs/b.png 2x">')

    def test_html_shown_as_code_stays_as_it_is_written(self) -> None:
        for code in (
            'Write `<img src="docs/a.png">`.',
            '```html\n<a href="docs/a.md">\n```',
            '1. a\n   ```\n   <a href="b">\n   ```',
        ):
            with self.subTest(code):
                self.assertEqual(description(code), code)

    def test_html_that_gives_no_relative_address_stays(self) -> None:
        for html in (
            '<a href="#quick-start">x</a>',
            '<a href="https://example.com/x">x</a>',
            '<img src="https://example.com/a.png" alt="src=docs/a.png">',
            '<p data-src="docs/a.png">src="docs/a.png"</p>',
        ):
            with self.subTest(html):
                self.assertEqual(description(html), html)

    def test_every_link_within_the_page_finds_its_anchor_as_pypi_writes_it(self) -> None:
        # readme_renderer, which PyPI uses, puts user-content- before the name in the link only.
        made = description(self.readme)
        links = {a or b for a, b in re.findall(r'\]\(#([^)]+)\)|\bhref="#([^"]+)"', made)}
        self.assertTrue(links)
        for name in links:
            with self.subTest(name):
                self.assertIn(f'<a id="user-content-{name}"></a>', made)
                self.assertIn(f'<a id="{name}"></a>', made)

    def test_the_image_is_built_with_setup_py(self) -> None:
        copied = re.search(
            r"^COPY (.*pyproject\.toml.*) \./$", (files.ROOT / "Dockerfile").read_text(encoding="utf-8"), re.M
        )
        assert copied, "the Dockerfile does not copy pyproject.toml"
        self.assertIn("setup.py", copied[1].split())
        self.assertIn("!setup.py", (files.ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines())


MARK = "docs/images/logo.svg"  # the drawing that every other image is compared with
CARD = "docs/images/social-preview.svg"
IMAGES = (MARK, CARD, "src/rolecrawl/images/icon.svg")
# The README's pictures, each drawn for a light page and for a dark one. GitHub shows the one that suits its page.
PAIRS = ("docs/images/wordmark-{}.svg", "docs/images/how-it-works-{}.svg")
PAGE = {"light": "#FFFFFF", "dark": "#0D1117"}  # what GitHub puts behind them
WORDS = re.compile(r'<path aria-label="([^"]+)" fill="([^"]+)"')  # words saved as outlines, and their colour


def drifted(images: dict[str, str]) -> list[str]:
    """The images, by path, that lack the heron or the orange of MARK, or that use a colour other than it and white."""

    def read(svg: str) -> tuple[list[str], set[str]]:
        return re.findall(r'\sd="([^"]+)"', svg), set(re.findall(r'\sfill="([^"]+)"', svg))

    heron, orange = read(images[MARK])
    found = {path: read(svg) for path, svg in images.items()}
    return [
        path
        for path, (shapes, colours) in found.items()
        if len(heron) != 1 or shapes.count(heron[0]) != 1 or colours - {"#FFF"} != orange or len(orange) != 1
    ]


class TheMark(unittest.TestCase):
    """The heron is drawn once. Each image that holds it has the same drawing and the same orange (decision 0061)."""

    images = {path: (files.ROOT / path).read_text(encoding="utf-8") for path in IMAGES}  # noqa: RUF012 - never changed

    def test_every_image_has_the_same_heron_and_the_same_orange(self) -> None:
        self.assertEqual(drifted(self.images), [])

    def test_a_changed_drawing_or_colour_is_named(self) -> None:
        for path in IMAGES[1:]:
            for was, now in (("M8 60", "M9 60"), ("#E04B00", "#E04B01")):
                with self.subTest(path, changed=was):
                    self.assertIn(was, self.images[path])
                    self.assertEqual(drifted(self.images | {path: self.images[path].replace(was, now)}), [path])
        self.assertEqual(drifted(self.images | {MARK: self.images[MARK].replace("M8 60", "M9 60")}), list(IMAGES[1:]))

    def test_every_svg_in_the_repository_is_one_of_them(self) -> None:
        found = {
            p.relative_to(files.ROOT).as_posix() for top in ("docs", "src") for p in (files.ROOT / top).rglob("*.svg")
        }
        pictures = {pair.format(theme) for pair in PAIRS for theme in PAGE}
        self.assertEqual(found, {*IMAGES, *pictures})

    def test_the_card_says_its_words_in_its_title_and_asks_for_no_font(self) -> None:
        card = self.images[CARD]
        self.assertIn("<title>rolecrawl. Job hunting made simple</title>", card)
        self.assertNotRegex(card, r"<text|<style|font-")

    def test_the_readme_gives_a_dark_page_the_dark_picture_and_every_other_page_the_light_one(self) -> None:
        # PyPI removes <source>, so on its white page the <img> is all there is.
        readme = (files.ROOT / "README.md").read_text(encoding="utf-8")
        for pair in PAIRS:
            light, dark = (re.escape(pair.format(theme)) for theme in PAGE)
            found = re.findall(
                rf'<picture>\s*<source media="\(prefers-color-scheme: dark\)" srcset="{dark}">\s*<img src="{light}"',
                readme,
            )
            self.assertEqual(len(found), 1, pair)

    def test_the_readme_opens_with_the_wordmark_as_its_heading(self) -> None:
        readme = (files.ROOT / "README.md").read_text(encoding="utf-8")
        heading = readme.splitlines()[0]
        self.assertRegex(heading, r'\A<h1 align="center">.*<img [^>]*alt="rolecrawl"[^>]*></picture></h1>\Z')
        for theme in PAGE:
            self.assertIn(f'="{PAIRS[0].format(theme)}"', heading)


def colours(svg: str) -> list[str]:
    """Every colour an image uses, as it writes them."""
    return re.findall(r'\b(?:fill|stroke)="(#[^"]+)"', svg)


def contrast(one: str, other: str) -> float:
    """WCAG's contrast ratio between two colours written as #RRGGBB."""

    def light(colour: str) -> float:
        parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((light(one), light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class ReadmePictures(unittest.TestCase):
    """The README's own pictures look like the mark, and can be read on a light page and on a dark one."""

    svgs = {  # noqa: RUF012 - never changed
        (pair, theme): (files.ROOT / pair.format(theme)).read_text(encoding="utf-8") for pair in PAIRS for theme in PAGE
    }

    def test_each_has_the_heron_once_and_its_orange_is_the_only_colour_besides_greys(self) -> None:
        mark = (files.ROOT / MARK).read_text(encoding="utf-8")
        heron, orange = re.findall(r'\sd="([^"]+)"', mark)[0], colours(mark)[0]
        for name, svg in self.svgs.items():
            with self.subTest(name):
                self.assertEqual(svg.count(heron), 1)
                self.assertIn(orange, colours(svg))
                for colour in set(colours(svg)) - {orange}:
                    parts = [int(colour[i : i + 2], 16) for i in (1, 3, 5)]
                    self.assertLess(max(parts) - min(parts), 25, f"{colour} is no grey")

    def test_the_two_of_a_pair_differ_in_their_greys_only(self) -> None:
        for pair in PAIRS:
            with self.subTest(pair):
                light, dark = (self.svgs[pair, theme] for theme in PAGE)
                self.assertNotEqual(light, dark)
                self.assertEqual(re.sub(r"#[0-9A-F]{6}", "#", light), re.sub(r"#[0-9A-F]{6}", "#", dark))
                same = dict(zip(colours(light), colours(dark), strict=True))
                self.assertEqual([same[c] for c in colours(light)], colours(dark), "one grey became two")

    def test_words_have_a_contrast_of_4_5_to_1_and_the_mark_3_to_1(self) -> None:
        for (pair, theme), svg in self.svgs.items():
            # A panel, where there is one, is the first shape, and all the words are on it.
            first = colours(svg)[0]
            words = [colour for _, colour in WORDS.findall(svg)]
            behind = [PAGE[theme]] + ([first] if words else [])
            words = words or [colours(svg)[-1]]  # the wordmark, whose one word is its last shape
            for ground in behind:
                with self.subTest(pair, theme=theme, ground=ground):
                    self.assertGreaterEqual(min(contrast(w, ground) for w in words), 4.5)
                    self.assertGreaterEqual(contrast("#E04B00", ground), 3)

    def test_their_words_are_outlines_so_that_every_reader_sees_rolecrawls_own_fonts(self) -> None:
        for (pair, theme), svg in self.svgs.items():
            with self.subTest(pair, theme=theme):
                self.assertNotRegex(svg, r"<text|<style|font-|url\(|href=")
        steps = "Read rolecrawl, Filter your rules, Rate the AI, Choose you, Draft the AI, Apply you"
        said = " ".join(words for words, _ in WORDS.findall(self.svgs[PAIRS[1], "light"]))
        self.assertEqual(said, f"Every day, by itself When you decide {steps.replace(',', '')}")


PIP = re.compile(r"\b(?:pip3?|python3?\s+-m\s+pip|uv\s+pip)\s+(?:install|download)\b(.*)")


def unchecked_installs(text: str) -> list[str]:
    """Each pip install or download in a workflow or the Dockerfile that would fetch a package unchecked."""
    bad = []
    for line in text.splitlines():
        m = PIP.search(line)
        if not m or line.lstrip().startswith("#"):
            continue
        rest = m.group(1).replace("\\", " ").split("&&")[0].split()
        hashed = "--require-hashes" in rest and any(a.startswith("requirements/") for a in rest)
        targets = [a for a in rest if not a.startswith("-")]
        local = "--no-deps" in rest and "--no-build-isolation" in rest and targets == ["."]  # the project itself
        if not (hashed or local):
            bad.append(line.strip())
    return bad


WORKFLOWS = files.ROOT / ".github" / "workflows"


def workflows() -> list[Path]:
    return sorted(p for p in WORKFLOWS.iterdir() if p.suffix in (".yml", ".yaml"))


def run_blocks(text: str) -> list[str]:
    """Every run: script in a workflow, its continuation lines included."""
    blocks, lines = [], text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", line)
        if not m:
            continue
        indent, block = len(m.group(1)), [m.group(2)]
        for nxt in lines[i + 1 :]:
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent + (2 if line.lstrip().startswith("- ") else 0):
                break
            block.append(nxt)
        blocks.append("\n".join(block))
    return blocks


class HashedInstalls(unittest.TestCase):
    """Every package CI or the image installs is pinned and hash-checked (docs/development/decisions/0004)."""

    def test_every_pip_install_checks_hashes(self) -> None:
        for path in [*workflows(), files.ROOT / "Dockerfile"]:
            with self.subTest(path.name):
                self.assertEqual(unchecked_installs(path.read_text(encoding="utf-8")), [])

    def test_the_check_catches_an_unchecked_install(self) -> None:
        for line in (
            "      - run: pip install ruff==0.17.7",
            "RUN pip install --no-cache-dir '.[api]'",
            "      - run: pip install --no-deps --no-build-isolation requests",
            "      - run: python -m pip download coverage",
            "      - run: pip3 install build",
        ):
            with self.subTest(line):
                self.assertEqual(unchecked_installs(line), [line.strip()])
        self.assertEqual(unchecked_installs("      - run: pip install --no-deps --no-build-isolation ."), [])

    def test_a_build_never_fetches_its_own_tools(self) -> None:
        for path in workflows():
            for block in run_blocks(path.read_text(encoding="utf-8")):
                if re.search(r"python3? -m build\b", block):
                    with self.subTest(path.name):
                        self.assertIn("--no-isolation", block)

    def test_every_requirement_is_pinned_and_hashed(self) -> None:
        for path in sorted((files.ROOT / "requirements").glob("*.txt")):
            with self.subTest(path.name):
                text = path.read_text(encoding="utf-8")
                body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
                entries = re.split(r"\n(?=[A-Za-z0-9])", body.strip())
                self.assertTrue(entries)
                for entry in entries:
                    self.assertRegex(entry, r"^[a-z0-9-]+==\S+")
                    self.assertIn("--hash=sha256:", entry)


def job(text: str, name: str) -> str:
    """One job of a workflow, from its key to the next job's."""
    found = re.search(rf"(?ms)^  {re.escape(name)}:\n.*?(?=^  [\w-]+:\n|\Z)", text)
    assert found, f"no job {name}"
    return found[0]


class WheelOnWindows(unittest.TestCase):
    """The wheel is installed and run on Windows as on Linux (decision 0012)."""

    ci = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")

    def test_the_windows_job_runs_on_windows_latest_in_bash(self) -> None:
        windows = job(self.ci, "package-windows")
        self.assertIn("    name: Install the wheel on Windows\n", windows)
        self.assertIn("    runs-on: windows-latest\n", windows)
        self.assertIn("    defaults:\n      run:\n        shell: bash\n", windows)

    def test_the_windows_job_installs_and_checks_as_the_linux_job_does(self) -> None:
        linux, windows = (
            [b for b in run_blocks(job(self.ci, name)) if not b.strip().startswith("shell:")]  # not defaults: run:
            for name in ("package", "package-windows")
        )
        self.assertEqual(len(windows), len(linux))
        self.assertEqual(windows[:-1], linux[:-1])
        self.assertTrue(windows[-1].startswith("|\n          rolecrawl.exe --help\n"))
        self.assertEqual(windows[-1].replace("rolecrawl.exe --help", "rolecrawl --help", 1), linux[-1])

    def test_the_linux_job_still_runs_on_ubuntu_latest_alone(self) -> None:
        linux = job(self.ci, "package")
        self.assertIn("    name: Install the wheel\n", linux)
        self.assertIn("    runs-on: ubuntu-latest\n", linux)
        self.assertNotIn("shell:", linux)


class RunsOnMain(unittest.TestCase):
    """GitHub marks a commit as failed when its run was stopped, so nothing stops one on main (decision 0072)."""

    def test_a_push_stops_the_older_run_of_its_pull_request_and_never_one_on_main(self) -> None:
        ci = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
        settings = re.search(r"(?m)^concurrency:\n((?:  .+\n)+)", ci)
        assert settings, "ci.yml has no concurrency group"
        # Only a pull request has a number. The ID of a run is its own, so on main no two runs share a group.
        group = "${{ github.workflow }}-${{ github.event.pull_request.number || github.run_id }}"
        self.assertEqual(settings[1], f"  group: {group}\n  cancel-in-progress: true\n")


class PinnedEverywhere(unittest.TestCase):
    """Workflows, images and Dependabot keep the conventions in releases-and-ci.md's Workflow security."""

    def test_no_expression_is_written_into_a_run_script(self) -> None:
        for path in workflows():
            for block in run_blocks(path.read_text(encoding="utf-8")):
                with self.subTest(path.name):
                    self.assertNotIn("${{", block)

    def test_the_run_block_reader_sees_an_expression(self) -> None:
        sample = '      - run: echo "${{ github.event.pull_request.title }}"\n      - run: |\n          echo ok\n'
        self.assertIn("${{", run_blocks(sample)[0])

    def test_every_image_is_pinned_to_a_digest(self) -> None:
        compose = (files.ROOT / "deploy" / "compose.yaml").read_text(encoding="utf-8")
        images = re.findall(r"^\s*image:\s*(\S+)", compose, re.MULTILINE)
        fixed = [i for i in images if not i.startswith("${")]  # the user's own image, named in .env
        self.assertTrue(fixed)
        for image in fixed:
            self.assertIn("@sha256:", image)
        for line in (files.ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
            if line.startswith("FROM "):
                self.assertIn("@sha256:", line)

    def test_dependabot_watches_every_pin_after_a_week(self) -> None:
        text = (files.ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        entries = re.split(r"\n  - package-ecosystem: ", text)[1:]
        self.assertEqual(sorted(e.split()[0] for e in entries), ["docker", "docker-compose", "github-actions", "pip"])
        for entry in entries:
            with self.subTest(entry.split()[0]):
                self.assertRegex(entry, r"cooldown:\s*\n\s+default-days: 7\b")

    def test_each_architecture_pushed_is_scanned_first(self) -> None:
        text = (WORKFLOWS / "publish-image.yml").read_text(encoding="utf-8")
        push = text.index("push: true")
        pushed = re.search(r"platforms: (\S+)", text[push - 400 : push + 400])
        assert pushed, "the push step names no platforms"
        for platform in pushed.group(1).split(","):
            with self.subTest(platform):
                loaded = text.index(f"platforms: {platform}\n")
                scan = text.index("trivy-action", loaded)
                self.assertLess(scan, push)


class ImageRuns(unittest.TestCase):
    """The image has what rolecrawl runs, starts Python cleanly, and is run before it is published (decision 0017)."""

    dockerfile = re.sub(r"\\\n", " ", (files.ROOT / "Dockerfile").read_text(encoding="utf-8"))
    steps = tuple(ln for ln in dockerfile.splitlines() if ln.startswith("RUN "))

    def test_the_image_installs_git_for_the_registry(self) -> None:
        installs = [m[1].split() for ln in self.steps for m in re.finditer(r"apt-get install ([^&]*)", ln)]
        self.assertIn("git", [word for words in installs for word in words])

    def test_setuptools_is_removed_by_pip_and_not_file_by_file(self) -> None:
        removed = [m[1].split() for ln in self.steps for m in re.finditer(r"pip uninstall ([^&]*)", ln)]
        self.assertIn("setuptools", [word for words in removed for word in words])
        for ln in self.steps:
            for deleted in re.findall(r"rm -rf ([^&]*)", ln):
                self.assertNotIn("site-packages", deleted)

    def test_a_limit_on_processes_comes_with_an_init_that_clears_ended_ones_away(self) -> None:
        compose = (files.ROOT / "deploy" / "compose.yaml").read_text(encoding="utf-8")
        limited = [s for s in re.split(r"(?m)^  (?=\w+:$)", compose) if "pids_limit:" in s]
        self.assertTrue(limited)
        for service in limited:  # without one, ended browser processes add up to the limit
            self.assertRegex(service, r"(?m)^    init: true\b")

    def test_each_published_image_is_labelled_with_the_licences_of_what_it_holds(self) -> None:
        text = (WORKFLOWS / "publish-image.yml").read_text(encoding="utf-8")
        own = re.search(r'image\.licenses="([^"]+)"', self.dockerfile)
        assert own, "the Dockerfile has no licence label"
        self.assertIn("LicenseRef-", own[1])  # never rolecrawl's licence alone
        images = dict(re.findall(r'claude_code: "([01])"\n\s+licences: (.+)\n', text))
        self.assertEqual(images, {"0": own[1], "1": f"{own[1]} AND LicenseRef-Claude-Code"})
        self.assertIn("org.opencontainers.image.licenses=${{ matrix.licences }}\n", text)

    def test_each_image_is_run_between_its_build_and_its_scan(self) -> None:
        text = (WORKFLOWS / "publish-image.yml").read_text(encoding="utf-8")
        built = re.findall(r"tags: (rolecrawl:scan-\S+)", text)
        self.assertEqual(len(built), 2)
        for image in built:
            with self.subTest(image):
                self.assertIn(f"run: scripts/check_image.sh {image}\n", text)
                check = text.index(f"run: scripts/check_image.sh {image}\n")
                self.assertLess(text.index(f"tags: {image}\n"), check)
                self.assertLess(check, text.index(f"image-ref: {image}\n"))

    def test_a_pull_request_that_changes_the_image_runs_it_after_the_build(self) -> None:
        text = (WORKFLOWS / "image.yml").read_text(encoding="utf-8")
        built, check = "tags: rolecrawl:check\n", "run: scripts/check_image.sh rolecrawl:check\n"
        self.assertIn(built, text)
        self.assertIn(check, text)
        self.assertLess(text.index(built), text.index(check))


# A stand-in for docker: `manifest inspect` gives $MANIFEST, the image says it is for arm64, and `run` runs the
# script here, with the test's own folder of programs first on the PATH.
FAKE_DOCKER = """#!/bin/sh
case "$1 $2" in
    "manifest inspect") echo "$MANIFEST" ;;
    "image inspect") echo arm64 ;;
    *) while [ "$1" != -s ]; do shift; done; exec sh "$@" ;;
esac
"""


@posix_only("the script is Bash, run on GitHub's Linux runners")
class ImageFitsItsArchitecture(unittest.TestCase):
    """scripts/check_image.sh fails an image made of another architecture's programs, and a pin that would make one."""

    def check(self, manifest: str) -> subprocess.CompletedProcess[str]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        programs = Path(tmp.name)
        for name, machine in (("python3", 62), ("git", 183), ("node", 183), ("claude", 62)):
            (programs / name).write_bytes(b"\x7fELF".ljust(18, b"\0") + struct.pack("<H", machine))
        (programs / "docker").write_text(FAKE_DOCKER, encoding="utf-8")
        for program in programs.iterdir():
            program.chmod(0o755)
        return subprocess.run(
            ["bash", str(files.ROOT / "scripts" / "check_image.sh"), "rolecrawl:test"],
            env=os.environ
            | {"PATH": f"{programs}{os.pathsep}{os.environ['PATH']}", "DOCKER": "docker", "MANIFEST": manifest},
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )

    def test_a_program_built_for_another_architecture_is_a_fault(self) -> None:
        done = self.check('{"manifests": []}')
        self.assertEqual(done.returncode, 1)
        self.assertIn("python3 is built for ELF machine 62, not for arm64", done.stderr)
        self.assertIn("claude is built for ELF machine 62, not for arm64", done.stderr)
        self.assertNotIn("git is built", done.stderr)

    def test_a_pin_that_is_one_architectures_image_is_a_fault(self) -> None:
        done = self.check('{"config": {}, "layers": []}')
        self.assertEqual(done.returncode, 1)
        for image in ("python:", "nginx:"):
            self.assertRegex(done.stderr, rf"FAIL: {image}\S+ is not an index of every architecture")
