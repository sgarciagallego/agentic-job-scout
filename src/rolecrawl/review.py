"""Stage 3, review: Claude reads each advert against Evidence.md and decides if it fits.

Claude gets no tools, and the advert is treated as data. The call goes through
`llm.verdict`, to the AI and the model that the settings name for reviews. Only
listings that passed the gate are sent, up to `max_reviews_per_run`.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import ai, files, llm, places, settings
from .common import Config, Job
from .settings import OLD_EMPLOYMENT

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["include", "exclude"]},
        "skills_fit": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "values": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "values_why": {"type": "string"},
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
        "what_they_do": {"type": "string"},
        "reason": {"type": "string"},
        "gaps": {"type": "string"},
        "confidence": {"type": "string", "enum": ["High", "Medium", "Low"]},
        "needs_check": {"type": "boolean"},
        "would_change": {"type": "string"},
    },
    "required": [
        "decision",
        "skills_fit",
        "values",
        "values_why",
        "company_name",
        "remote",
        "location",
        "closes",
        "open_to_home",
        "location_evidence",
        "employment",
        "eligibility_note",
        "what_they_do",
        "reason",
        "gaps",
        "confidence",
        "needs_check",
        "would_change",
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
        ask = f"whether applicants in {country} are accepted"
        if ask not in (v.get("would_change") or ""):
            v["would_change"] = "; ".join(x for x in (v.get("would_change"), ask) if x)
    return v


def review_one(job: Job, cfg: Config, evidence: str) -> dict[str, Any]:
    """Claude's verdict on one advert, or {"decision": "error", ...} if the call fails.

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
    prompt = f"{advert_block(job)}\n\n{files.DATA.format('advert')} Return the JSON verdict."
    try:
        v = llm.verdict(
            system, prompt, schema(home), by=llm.chosen(cfg, "review"), context=context, effort=cfg.get("review_effort")
        )
        return settle_location(v, home["name"])
    except llm.UnavailableError:
        raise  # no point asking again for the next advert: the run stops and says why
    except llm.ClaudeError as e:  # recorded as an error verdict and retried next run
        return {"decision": "error", "fault": e.fault.name, "reason": f"review failed: {e.said or e}"}
    except Exception as e:  # noqa: BLE001 - anything else, such as a prompt that cannot be filled in, is too
        return {"decision": "error", "fault": ai.Fault.BROKEN.name, "reason": f"review failed: {e}"}


def review(jobs: list[Job], cfg: Config, workers: int = 3) -> list[Job]:
    """Add a `verdict` to each listing, reviewing a few at a time.

    Once Claude is out of reach no other call is started, and that error is raised when those under way have ended.
    Each listing reviewed by then has its verdict, as it is paid for, and the others have none. Beside it is `by`, the
    AI and the model that gave it: a listing saved without one is from before that was kept.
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
            j["verdict"] = review_one(j, cfg, evidence)
            j["by"] = {"ai": row.name, "model": model}
        except llm.UnavailableError as e:
            stopped.append(e)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(give_verdict, jobs))  # list: so any other error is raised here
    if stopped:
        raise stopped[0]
    return jobs
