"""Stage 3, review: Claude reads each advert against Evidence.md and decides if it fits.

Claude gets no tools, and the advert is treated as data. The call goes through
`llm.verdict`, to the AI and the model that the settings name for reviews. Only
listings that passed the gate are sent, up to `max_reviews_per_run`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import ai, files, llm, places, settings
from .listings import Job
from .saved_files import today
from .settings import OLD_EMPLOYMENT
from .settings_file import Config

log = logging.getLogger(__name__)

# From hiring_for on, the fields are what the role's Index note says, each under a heading of its own (layout.py)
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["include", "exclude"]},
        "skills_fit": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "values": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "company_name": {"type": "string"},
        "remote": {"type": "string", "enum": ["UK", "Europe", "Worldwide", "Unclear"]},
        "location": {"type": "string"},
        "closes": {"type": "string"},
        "open_to_home": {"type": "string", "enum": ["Yes", "No", "Not stated"]},
        "location_evidence": {"type": "string"},
        "employment": {
            "type": "string",
            "enum": ["Permanent full-time", "Fixed-term", "Contract", "Part-time", "Internship", "Not stated"],
        },
        "eligibility_note": {"type": "string"},
        "reason": {"type": "string"},
        "gaps": {"type": "string"},
        "confidence": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "needs_check": {"type": "boolean"},
        "hiring_for": {"type": "string"},
        "why_it_fits": {"type": "string"},
        "values_why": {"type": "string"},
        "falls_short": {"type": "string"},
        "lacks": {"type": "array", "items": {"type": "string"}},
        "has_in_part": {"type": "array", "items": {"type": "string"}},
        "nice_to_have": {"type": "array", "items": {"type": "string"}},
        "to_check": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "decision",
        "skills_fit",
        "values",
        "company_name",
        "remote",
        "location",
        "closes",
        "open_to_home",
        "location_evidence",
        "employment",
        "eligibility_note",
        "reason",
        "gaps",
        "confidence",
        "needs_check",
        "hiring_for",
        "why_it_fits",
        "values_why",
        "falls_short",
        "lacks",
        "has_in_part",
        "nice_to_have",
        "to_check",
    ],
}


def schema(home: dict[str, Any]) -> dict[str, Any]:
    """The verdict schema, with the remote values for the candidate's country and region."""
    remote = {"type": "string", "enum": [home["short"], home["region"], "Worldwide", "Unclear"]}
    return SCHEMA | {"properties": SCHEMA["properties"] | {"remote": remote}}


def where_they_work(cfg: Config, country: str) -> str:
    """The eligibility rule for location, from work_setup: 'remote and open to someone living in the UK', and so on."""
    setup = cfg["work_setup"]
    ways = [f"remote and open to someone living in {country}"] if "remote" in setup else []
    near = ", ".join(cfg["commutable"])
    if "hybrid" in setup:
        days = cfg["office_days_max"]
        most = "" if days >= 5 else f" asking at most {days} office day{'s' if days > 1 else ''} a week"
        ways.append(f"hybrid{most}, with the office in or near {near}")
    if "on-site" in setup:
        ways.append(f"on-site in or near {near}")
    return " or ".join(ways)


def employment_terms(cfg: Config) -> str:
    """The employment you accept, from employment_types and your own words: "permanent or contract, full-time only"."""
    kinds = [k for k in cfg["employment_types"] if k != "part-time"]
    part_time = "part-time" in cfg["employment_types"]
    own: str = cfg["employment"].strip()
    if own and cfg.get("employment_unset"):
        return own  # written before employment_types, to say it all
    if own in OLD_EMPLOYMENT and cfg["employment_types"] == ["permanent"]:
        return own  # what rolecrawl shipped before employment_types: it says the same
    terms = f"{' or '.join(kinds)}, full-time {'or part-time' if part_time else 'only'}"
    return f"{terms}; {own}" if own else terms


def advert_block(job: Job) -> str:
    """The advert as Claude sees it: the board's fields, any doubt the gate raised about the place, then the text.

    It's built with `files.as_data`, as research's is, so the advert can't close its own block.
    """
    fields = [
        f"Company: {job['co']}",
        f"Title: {job['title']}",
        f"Location: {job['loc']}",
        f"Employment: {job['employment']}",
        f"Pay: {job['pay']}",
        f"URL: {job['url']}",
    ]
    if job.get("based"):
        fields.append(f"Employer's place, from the job board (not a hiring rule): {job['based']}")
    if job.get("where_doubt"):
        fields.append(f"Doubt about the location: {job['where_doubt']}")
    return files.as_data("advert", "\n".join(fields) + f"\n\n{job['text'][:14000]}")


def settle_location(v: dict[str, Any], country: str) -> dict[str, Any]:
    """Hold the verdict to its own answer on location, so a doubt can't be included in silence.

    A role that isn't open to someone in `country` is excluded, and one whose advert doesn't
    say is kept but marked to check, with the question to ask.
    """
    if v.get("open_to_home") == "No" and v["decision"] == "include":
        v["decision"] = "exclude"
        v["reason"] = f"Not open to someone living in {country}: {v.get('location_evidence') or 'see the advert'}"
    elif v.get("open_to_home") == "Not stated":
        v["needs_check"] = True
        ask = f"Do they accept applicants in {country}? The advert does not say."
        asks = list(v.get("to_check") or [])
        if ask not in asks and not any(country in a and "accept" in a for a in asks):
            v["to_check"] = [*asks, ask]
    return v


KEPT = "rated.jsonl"  # in STATE
KEPT_DAYS = 14  # an advert that no run asked about for this long is closed or was edited


class Kept:
    """The ratings of a run that has not ended, each saved as it comes in.

    A run remembers an advert only once its role is on the board. So a run that was stopped, by you or by a computer
    that went off, had paid for ratings that nothing remembered. The next run finds them here, and asks for none twice.

    Each is saved under a code made from the whole question: the rules, your evidence, the advert, and which AI and
    model. So a rating is used again only where the AI would be asked the very same thing. `end` lets go of those used.
    """

    def __init__(self, path: Path | None) -> None:
        """With no `path`, as for a preview, nothing is saved or found."""
        self.path = path
        self.again = 0  # how many ratings of an earlier run this one used
        self.unsaved = 0  # how many of this run could not be saved
        self._found: dict[str, dict[str, Any]] = {}
        self._given: dict[str, str] = {}  # the day of each of those
        self._used: dict[str, dict[str, Any]] = {}
        self._turn = threading.Lock()  # a few adverts are rated at a time
        if path is None or not path.exists():
            return
        oldest = (date.today() - timedelta(days=KEPT_DAYS)).isoformat()
        with suppress(OSError):
            for line in path.read_bytes().splitlines():
                with suppress(ValueError, TypeError, KeyError, RecursionError):  # a line that was cut off
                    saved = json.loads(line)
                    if isinstance(saved["verdict"], dict) and saved["given"] >= oldest:
                        self._found[str(saved["question"])] = saved["verdict"]
                        self._given[str(saved["question"])] = saved["given"]

    def get(self, code: str) -> dict[str, Any] | None:
        """The rating given to this very question, or None."""
        with self._turn:
            if (verdict := self._found.get(code)) is None:
                return None
            self.again += 1
            self._used[code] = verdict
            return dict(verdict)

    def add(self, code: str, verdict: dict[str, Any]) -> None:
        """Save one rating. When it cannot be, as on a full disk, the run goes on: it has the rating itself."""
        with self._turn:
            self._used[code] = dict(verdict)
            if self.path is None:
                return
            try:
                files.add_private(self.path, self._line(code, verdict))
            except OSError as e:
                self.unsaved += 1
                log.warning("a rating could not be kept in case this run is stopped: %s", e.strerror)

    def end(self, unwritten: bool) -> None:
        """The run remembers its adverts itself now, so their ratings can go.

        They stay when some of its roles are `unwritten`, as those adverts are not remembered. So do an earlier run's
        that this one had no use for, until they are KEPT_DAYS old. It may not have reached those adverts, as with a
        limit, or not have seen them, as when their job board was down.
        """
        if self.path is None:
            return
        stay = {code: v for code, v in self._found.items() if code not in self._used} | (
            self._used if unwritten else {}
        )
        with suppress(OSError):  # then the next run finds ratings of adverts it does not ask about
            if stay:
                files.write_whole(self.path, "".join(self._line(c, v) for c, v in stay.items()), private=True)
            else:
                self.path.unlink(missing_ok=True)

    def _line(self, code: str, verdict: dict[str, Any]) -> str:
        """One rating, on a new line: what a stop cut off before it then spoils no other."""
        given = self._given.get(code) or today()
        return "\n" + json.dumps({"question": code, "given": given, "verdict": verdict})


def review_one(job: Job, cfg: Config, evidence: str, kept: Kept | None = None) -> dict[str, Any]:
    """Claude's verdict on one advert, or {"decision": "error", ...} if the call fails. One in `kept` is not asked again.

    That one has the `fault`, which publish.review_failure explains, and in `reason` what the AI said of it, which only
    the day's file may show.
    """
    home = places.country(cfg)
    system = files.prompt(
        "review",
        country=home["name"],
        short=home["short"],
        region=home["region"],
        region_terms=" or ".join(places.region_terms(home)),
        name=cfg["first_name"],
        candidate=cfg["candidate"],
        never="; ".join(cfg["never"]) or "nothing listed",
        off=", ".join(cfg["off_stack_must_haves"]) or "a skill their evidence lists as a gap",
        # Your job titles stand in until you say what you are best at (init --only skills)
        strengths="; ".join(cfg["strengths"] or settings.plain_titles(cfg["job_titles"]) or cfg["job_titles"]),
        adjacent=", ".join(cfg["adjacent_stack"]) or "none listed",
        field=cfg["field"],
        employment=employment_terms(cfg),
        where=where_they_work(cfg, home["name"]),
        mission_rule=cfg["mission_rule"],
        values=", ".join(cfg.get("personal_values") or []) or "none given",
        outside=", ".join(cfg["outside_field"]) or "anything that isn't their field",
        language=places.language(cfg),
    )
    context = f"<evidence>\n{evidence}\n</evidence>"
    # A role you add is tracked whatever the verdict, so its note needs every field, where a run's is not written
    whole_note = f" {cfg['first_name']} chose this advert, so fill every field, also if you exclude it."
    prompt = (
        f"{advert_block(job)}\n\n{files.DATA.format('advert')} Return the JSON verdict."
        f"{whole_note if job.get('by_hand') else ''}"
    )
    by, effort, form = llm.chosen(cfg, "review"), cfg.get("review_effort"), schema(home)
    whole = json.dumps([by.provider.name, by.model, effort, system, context, prompt, form])
    code = hashlib.sha256(whole.encode("utf-8", "surrogatepass")).hexdigest()
    if kept and (rated := kept.get(code)):
        return rated
    try:
        v = settle_location(
            llm.verdict(system, prompt, form, by=by, context=context, effort=effort),
            home["name"],
        )
    except llm.UnavailableError:
        raise  # no point asking again for the next advert: the run stops and says why
    except llm.ClaudeError as e:  # recorded as an error verdict and retried next run
        return {"decision": "error", "fault": e.fault.name, "reason": f"review failed: {e.said or e}"}
    except Exception as e:  # noqa: BLE001 - anything else, such as a prompt that cannot be filled in, is too
        return {"decision": "error", "fault": ai.Fault.BROKEN.name, "reason": f"review failed: {e}"}
    if kept:
        kept.add(code, v)
    return v


def review(jobs: list[Job], cfg: Config, workers: int = 3, kept: Kept | None = None) -> list[Job]:
    """Add a `verdict` to each listing, reviewing a few at a time.

    Once Claude is out of reach no other call is started, and that error is raised when those under way have ended.
    Each listing reviewed by then has its verdict, as it is paid for, and the others have none. Beside it is `by`, the
    AI and the model that gave it: a listing saved without one is from before that was kept. `kept` has the ratings of
    a run that was stopped, and gets those of this one.
    """
    evidence = Path(cfg["evidence_file"]).read_text(encoding="utf-8")
    for j in jobs:
        j.pop("verdict", None)  # one from an earlier run, in adverts read with --from
        j.pop("by", None)
    row, model = llm.chosen(cfg, "review")
    stopped: list[llm.UnavailableError] = []

    def give_verdict(j: Job) -> None:
        if stopped:
            return
        try:
            j["verdict"] = review_one(j, cfg, evidence, kept)
            j["by"] = {"ai": row.name, "model": model}
        except llm.UnavailableError as e:
            stopped.append(e)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(give_verdict, jobs))  # list: so any other error is raised here
    if stopped:
        raise stopped[0]
    return jobs
