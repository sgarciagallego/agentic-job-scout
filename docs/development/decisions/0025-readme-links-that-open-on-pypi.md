<!-- Diátaxis: explanation -->
# 0025. README links that open on PyPI

## 🚦 Status

Accepted, 2026-12-22. Changed in part by [0060](0060-the-look-of-the-readme-and-the-guides.md): `setup.py` reads the addresses in HTML too.

## 🧩 Context

The package's description on PyPI is `README.md` as it is. Its links to `docs/` and other files are relative, so they work on GitHub and open nothing on PyPI. The PyPA's guide says that relative paths do not resolve there ([making a PyPI-friendly README](https://packaging.python.org/en/latest/guides/making-a-pypi-friendly-readme/)).

Links within the page fail too. PyPI's renderer writes `#quick-start` as `#user-content-quick-start`, and leaves the README's own anchors without that prefix.

Projects handle this in two ways:

- **A build plugin.** pydantic and pytest-cov use [hatch-fancy-pypi-readme](https://github.com/hynek/hatch-fancy-pypi-readme), whose own example makes relative links absolute. It needs hatchling.
- **A few lines in `setup.py`.** [TorchMetrics](https://github.com/Lightning-AI/torchmetrics) points its README's paths at the release being built.

setuptools lets `pyproject.toml` list `readme` as [dynamic](https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html), and takes the value from `setup.py`.

## 🎯 Decision

We will rewrite the links in `setup.py`, as the package is built.

- A relative link points to the file on GitHub, at the tag of the version being built. A relative image points to the raw file there.
- Each anchor is written twice, with PyPI's prefix and without it.
- `README.md` stays as it is, and everything else about the package stays in `pyproject.toml`.
- The `Dockerfile` copies `setup.py`, because the image builds the package too.

We rejected:

- **hatch-fancy-pypi-readme.** It would add two build dependencies and change the build backend.
- **Full addresses in `README.md`.** A reader on a branch or an older tag would be sent to another version.
- **A step in `publish-package.yml` alone.** A build from a clone or the sdist would then differ from the published one.

This was checked against the [dependencies](../checklists/dependencies-and-releases.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- Every link on the PyPI page opens, at the version that the page describes. A version already published keeps its old page.
- A user has nothing to do, and nothing breaks.
- The build now runs a short script of ours. Without `setup.py` it stops, because `readme` has no value.
- The script reads plain inline Markdown links only. A test fails if the README starts to use a form that it cannot read.
