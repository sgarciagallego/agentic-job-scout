<!-- Diátaxis: reference -->
# Checklist: code and tests

Use this for any change to Python or shell code, and to its tests. Ruff, mypy and the tests already check layout, naming style, types, complexity, dead code and blind excepts. They also check the direction of imports, and that each test asserts something ([Standards](../standards.md#code)). This list is what they cannot see. The sources are listed in [Sources](../sources.md#code-files-and-releases).

<a id="the-code"></a>

## 🐍 The code

- [ ] **It does what is needed now, in the simplest way that reads clearly,** and in the style of the code around it. No option, layer or parameter is there for a need nobody has yet.
  Source: Google, what to look for in a code review: "Encourage developers to solve the problem they know needs to be solved *now*, not the problem that the developer speculates *might* need to be solved in the future" ([Google](https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md)); PEP 20, "Simple is better than complex" ([PEP 20](https://raw.githubusercontent.com/python/peps/main/peps/pep-0020.rst)).
- [ ] **No error is hidden.** An `except` names the errors it expects and holds as little code as it can. What it does not raise again, it logs or says, or a comment gives the reason.
  Source: PEP 20, "Errors should never pass silently. Unless explicitly silenced." ([PEP 20](https://raw.githubusercontent.com/python/peps/main/peps/pep-0020.rst)); PEP 8, "limit the ``try`` clause to the absolute minimum amount of code necessary" ([PEP 8](https://raw.githubusercontent.com/python/peps/main/peps/pep-0008.rst)).
- [ ] **A comment says why, and is still true after the change.** Code that needs a comment to say what it does is made simpler first.
  Source: PEP 8, "Comments that contradict the code are worse than no comments" ([PEP 8](https://raw.githubusercontent.com/python/peps/main/peps/pep-0008.rst)); Google, "comments are for information that the code itself can't possibly contain, like the reasoning behind a decision" ([Google](https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md)).
- [ ] **A docstring says what comes back or what the function does,** and never repeats its parameters.
  Source: PEP 257, 'The one-line docstring should NOT be a "signature" reiterating the function/method parameters' ([PEP 257](https://raw.githubusercontent.com/python/peps/main/peps/pep-0257.rst)).
- [ ] **New state that changes is passed along or held by an object, not in a module's global.** Where a global is the right choice, such as a cache, a comment says why.
  Source: Google's Python style guide, "Avoid mutable global state" ([Google](https://raw.githubusercontent.com/google/styleguide/gh-pages/pyguide.md)).
- [ ] **Code that moves to another module takes its checks with it.** The new module is in each area of `scripts/areas.toml` that the old one was in because of that code, or `defines` there names it. It is in the [code map](../pipeline.md#the-code) too. `FETCHING` in `scripts/check_change.py` names it when it fetches, or says what may be fetched. So does a skill in `.agents/skills/` that named the old one for that code. No test sees one of these that is missing.
  Source: project rule, [decision 0075](../decisions/0075-moved-code-keeps-its-checks.md).
- [ ] **Another program is started by the path `files.program_path` finds.**
  Source: project rule, [Linux, macOS and Windows](../standards.md#linux-macos-and-windows).
- [ ] **It works on Linux, macOS and Windows,** or the page on their differences says where it does not.
  Source: project rule, [Linux, macOS and Windows](../standards.md#linux-macos-and-windows).
- [ ] **A shell script quotes its variables and sends its errors to stderr.**
  Source: Google's shell style guide, "All error messages should go to `STDERR`" and "Always quote strings containing variables" ([Google](https://raw.githubusercontent.com/google/styleguide/gh-pages/shellguide.md)).

<a id="the-tests"></a>

## 🧪 The tests

- [ ] **A test fails without the change.** Undo the change, see it fail, and put the change back. The edges are tested too: nothing, one, too many, and the wrong kind.
  Source: Google, "Will the tests actually fail when the code is broken?" ([Google](https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md)).
- [ ] **Each test stands alone,** in any order, and leaves nothing behind.
  Source: Python, `unittest`: a test "should be entirely self contained, such that it can be run either in isolation or in arbitrary combination with any number of other test cases" ([Python](https://raw.githubusercontent.com/python/cpython/main/Doc/library/unittest.rst)).
- [ ] **A fake replaces only the edge: the network, the AI, the clock or another program.** It is patched where the code looks it up.
  Source: Python, `unittest.mock`: "The basic principle is that you patch where an object is *looked up*, which is not necessarily the same place as where it is defined" ([Python](https://raw.githubusercontent.com/python/cpython/main/Doc/library/unittest.mock.rst)).
- [ ] **A test expects what each system really gives.** The command in a message comes from `files.program()`, and two paths are compared after `Path.resolve()`. A stand-in program names the encoding of each file it opens. [How to see it on Linux](../releases-and-ci.md#see-a-failure-of-another-system-on-linux) has a command for each.
  Source: project rule, [Linux, macOS and Windows](../standards.md#linux-macos-and-windows).
- [ ] **A test that waits for another program fails as soon as that program ends early,** and says so. Otherwise it waits until the whole job is stopped, and nothing after it is tested.
  Source: project rule.
- [ ] **A test that waits for another of its threads does so through `wait_for`,** in `tests/support.py`. It waits up to two minutes, then fails that test and says why. A CI machine can need more than 5 seconds for one step, and a stand-in that goes on too early fails the next test instead.
  Source: project rule.
- [ ] **A test with a time limit gives it at least 0.05 seconds.** The clock of Python 3.12 on Windows moves in steps of about 0.016 seconds. A shorter limit can be over before the test has begun.
  Source: project rule.
- [ ] **A refactor starts with tests that pin what the code does,** and they pass unchanged after it.
  Source: project rule, [Standards](../standards.md#code).
