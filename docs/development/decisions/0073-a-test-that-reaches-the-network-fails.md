<!-- Diátaxis: explanation -->
# 0073. A test that reaches the network fails

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

No test may use the network. Nothing checked it. Each test puts a stand-in on the name that the code looks up. When code moves to another module, a stand-in left on the old name replaces nothing, and the test asks the real site.

Such a test still passes. The code under test expects sites that are down, so `common.fetch` catches every error and says "no answer". An error alone would be caught there too.

Every connection of one whole run was logged, before this change. Of 4,556 tests, one asked a real site. It wrote notes for an advert with no pay, so it looked up pay figures on `www.itjobswatch.co.uk` in every run.

How established tools do this:

| Tool | What it does | When the code catches the error |
|---|---|---|
| [pytest-socket](https://raw.githubusercontent.com/miketheman/pytest-socket/main/README.md) | Replaces Python's `socket` functions with ones that raise an error. It can let chosen hosts through | It also gives a warning, "so it stays visible even when code catches the error". The test passes |
| [Django](https://raw.githubusercontent.com/django/django/main/django/test/testcases.py) | A `SimpleTestCase` may not use the database. Its methods raise an `AssertionError` that names the test and says what to do | The test passes |
| [CPython](https://raw.githubusercontent.com/python/cpython/main/Doc/library/test.rst) | A test that needs the network asks for it by name, and is skipped unless the run allows it | Nothing stops a test that forgets to ask |

## 🎯 Decision

**1. Python itself says who reaches out.** `tests/no_network.py` adds an audit hook ([PEP 578](https://raw.githubusercontent.com/python/peps/main/peps/pep-0578.rst)). Python calls it before each lookup of a host and each connection, whichever library asks. The hook may "raise an exception to abort the operation" ([Python](https://raw.githubusercontent.com/python/cpython/main/Doc/library/sys.rst)). Ours refuses every host but this computer. The error names the host, the test and the line that asked, and says what to do.

**2. A caught error still fails the test.** The hook also writes down each host that was tried. Every test ends by reading that list, after its own clean-up, and fails when there is anything on it. What a thread tried is there too. What the set-up or tear-down of a class tried fails that class, and no test in it. After the last class nothing is left to fail, so the run itself ends with an error. A host that an error already told is struck off the list, so one attempt is one failure.

**3. A Python that a test starts has the hook too.** Python imports a module named `sitecustomize` as it starts ([Python](https://raw.githubusercontent.com/python/cpython/main/Doc/library/site.rst)). A copy of the guard goes into a folder under that name, and `PYTHONPATH` gives that folder to each child. This holds when a test gives the child an environment of its own. The child writes down what it tried, and the test that started it fails.

**4. The golden cases are let through.** They ask a real AI, and run only with `ROLECRAWL_REVIEW` set.

**5. The guard is one of the files that check the checks.** So a change to `tests/no_network.py` is Ask tier, as one to `tests/__init__.py` is.

The test that asked for pay figures has an advert that states its pay. The stand-in in `tests/support.py` that kept an AI's tests on this computer is gone, as the guard does the same for every test.

### Rejected

| Option | Why not |
|---|---|
| Install pytest-socket | It needs pytest, and the tests need nothing installed |
| Replace the functions of `socket` ourselves | Tests put stand-ins on the same names, and each would take the guard off that name. A module that imported a function earlier keeps the real one |
| Raise an error that `except Exception` does not catch | A thread or a child process still hides it |
| Run the tests with no network, by `unshare` | It works on Linux alone, and a caught error still passes |

## 📈 Consequences

- A test whose stand-in is on the wrong name fails, and says which site it asked. So code can move between modules with less risk.
- A test that needs a connection to fail uses a port that nothing listens on, from `support.closed_port`.
- The guard cannot see a program that is not Python, such as git, a browser or an AI's own program. A Python started with `-I` or `-E` ignores `PYTHONPATH`, so it has no guard either. A test that starts one puts a stand-in inside it.
- A proxy on this computer would pass a request on unseen. rolecrawl reads other sites through no proxy, and a test checks that.
- In a child, ours takes the place of a `sitecustomize` that the system has. [Homebrew's](https://raw.githubusercontent.com/Homebrew/homebrew-core/main/Formula/p/python@3.13.rb) sets the paths of installed packages, which the tests do not need.
- It guards against mistakes, and not against code that means harm. Audit hooks are "not suitable for implementing" a sandbox ([Python](https://raw.githubusercontent.com/python/cpython/main/Doc/library/sys.rst)).
- It took about 2% more processor time, in three files of tests timed with it and without it.
- Nothing changes for a user. It was checked against the checklists for code, contributing and documentation.
