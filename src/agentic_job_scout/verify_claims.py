#!/usr/bin/env python3
"""Check a CV or cover letter's claims against Profile/Evidence.md.

  ./scout claims "Acme"        any unique part of a role's folder name in documents_dir

Three checks, all on the HTML (what you'll render), sentence by sentence:

1. Numbers: every number in the draft (5,475 redirects, a 30% drop, seven sites...) must
   appear in Evidence.md, the master CV or the role's Ad note. Dates, phone numbers and
   WCAG versions are allowed.
2. Tools: every technology the draft names must be in Evidence.md or the master CV, outside
   the "Known gaps" section. Naming a tool you've only heard of is the most common way an
   AI-tailored CV invents experience ("used X" turning into "built X"). Sentences that say
   you haven't used something ("new to", "haven't", "not yet") are skipped, because naming a
   gap honestly is fine.
3. Rules: the hard rules in config.json "claim_rules" (tools you've only tried, wording
   you must never use, and so on).

Prints FAIL lines for anything that breaks a rule or has no source, and WARN lines for things
to read again. check_docs.py runs this too.
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from typing import Any

from . import roles
from .common import config
from .settings import rule_regex

_cfg = config()
EVIDENCE = Path(_cfg["evidence_file"])
MASTER: Path | None = _cfg["master_cv_path"]
NAME: str = _cfg["applicant_name"]

TOOLS = [
    "React",
    "Next.js",
    "TypeScript",
    "JavaScript",
    "Node.js",
    "Vue",
    "Angular",
    "Svelte",
    "SvelteKit",
    "Remix",
    "Gatsby",
    "Astro",
    "Nuxt",
    "Redux",
    "Zustand",
    "MobX",
    "GraphQL",
    "Apollo",
    "tRPC",
    "Prisma",
    "Zod",
    "Tailwind",
    "Sass",
    "Less",
    "CSS Modules",
    "styled-components",
    "Emotion",
    "Storybook",
    "Chromatic",
    "Jest",
    "Vitest",
    "Cypress",
    "Playwright",
    "Testing Library",
    "axe-core",
    "Lighthouse",
    "Biome",
    "ESLint",
    "Prettier",
    "Turborepo",
    "pnpm",
    "Vite",
    "Webpack",
    "Figma",
    "Storyblok",
    "Prismic",
    "DatoCMS",
    "Contentful",
    "Sanity",
    "Strapi",
    "Payload",
    "WordPress",
    "Drupal",
    "Shopify",
    "Kentico",
    "Vercel",
    "Netlify",
    "Cloudflare",
    "AWS",
    "Azure",
    "GCP",
    "Docker",
    "Kubernetes",
    "Terraform",
    "PostgreSQL",
    "Postgres",
    "MySQL",
    "MongoDB",
    "Redis",
    "Supabase",
    "Firebase",
    "SQL",
    "Python",
    "Django",
    "PHP",
    "Laravel",
    "Ruby",
    "Rails",
    "Go",
    "Rust",
    "Java",
    "Kotlin",
    "Swift",
    "React Native",
    "Flutter",
    "Express",
    "Motion",
    "Framer Motion",
    "GSAP",
    "Three.js",
    "WebGL",
    "D3",
    "Amplitude",
    "Optimizely",
    "LaunchDarkly",
    "Segment",
    "Google Analytics",
    "Algolia",
    "Stripe",
    "MCP",
    "Claude Code",
    "OpenAI",
    "LangChain",
    "n8n",
    "Zapier",
    "Sentry",
    "Datadog",
    "GitHub Actions",
    "Jira",
]
NEGATED = re.compile(
    r"haven't|have not|hasn't|not yet|new to|never|no experience|don't have|didn't|learning|"
    r"would be new|gap|unfamiliar|not used|isn't something",
    re.I,
)
ALLOWED_NUMBER = re.compile(
    r"^(19|20)\d\d$|^2\.[0-2]$|^[0-9]{1,2}$"
)  # years, WCAG 2.x, and small counts are checked as words below


def text_of(path: Path) -> list[str]:
    """Visible text of an HTML file, one sentence or list item per entry."""
    h = path.read_text()
    h = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", h)
    h = re.sub(r'(?is)<span class="todo">.*?</span>', " ", h)
    h = re.sub(r"(?i)</(p|li|h\d|dd|dt|div|tr)>|<br[^>]*>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    out = []
    for raw in t.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if line:
            out += [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if s.strip()]
    return out


def sources(folder: Path) -> tuple[str, str]:
    """What claims may rest on (Evidence.md outside Known gaps, plus the master CV), and the advert."""
    ev = EVIDENCE.read_text()
    supported = ev.split("## Known gaps")[0]
    master = " ".join(text_of(MASTER)) if MASTER and MASTER.is_file() else ""
    # The advert is the role's Ad note in the vault; older application folders kept their own copy.
    candidates = [_cfg["roles_dir"] / folder.name / f"{roles.AD}.md", folder / "Job advert.md"]
    advert = next((p.read_text() for p in candidates if p.exists()), "")
    return supported + "\n" + master, advert


def norm_num(s: str) -> str:
    return s.replace(",", "")


def numbers_in(s: str) -> set[str]:
    return {norm_num(m.group(0)) for m in re.finditer(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])", s)}


def tool_re(name: str) -> re.Pattern[str]:
    # Case-sensitive: tool names have fixed capitals, and "remix" or "express" in prose aren't tools.
    return re.compile(
        r"(?<![\w.-])"
        + re.escape(name)
        + r"(?![\w-])"
        + ("" if name != "Go" else r"(?!\s+(?:live|deep|to|through|beyond))")
    )


def check_file(
    path: Path, supported: str, advert: str, rules: list[dict[str, Any]], employer: str = ""
) -> tuple[list[str], list[str]]:
    """Failures and warnings for one HTML document's claims."""
    fails: list[str] = []
    warns: list[str] = []
    known_nums = numbers_in(supported) | numbers_in(advert)
    for s in text_of(path):
        # A phone number is a plus, a country code and at least 6 more digits or separators: "+44 7700 900123",
        # never "+35%". Anything looser lets a sentence with a figure skip every check.
        if re.search(r"\+\d{1,3}[\s\d()-]{6,}|@|https?://|www\.|\.com\b", s) and len(s) < 120:
            continue  # contact lines
        # 1. numbers
        for n in numbers_in(s) - known_nums:
            if not ALLOWED_NUMBER.match(n):
                fails.append(f'number {n} isn\'t in Evidence.md, the master CV or the advert: "{s[:110]}"')
        # 2. tools
        if not NEGATED.search(s):
            for tool in TOOLS:
                if tool.lower() == employer.lower():
                    continue  # the employer's own name in its own application
                if tool_re(tool).search(s) and not tool_re(tool).search(supported):
                    in_ad = bool(tool_re(tool).search(advert))
                    fails.append(
                        f'names {tool}, which isn\'t in your evidence{" (it is in the advert)" if in_ad else ""}: "{s[:110]}"'
                    )
        # 3. rules
        for r in rules:
            if r.get("skip_if_gap") and NEGATED.search(s):
                continue
            if rule_regex(r).search(s) and not (r.get("unless") and re.search(r["unless"], s, re.I)):
                (fails if r.get("level", "fail") == "fail" else warns).append(f'{r["message"]}: "{s[:110]}"')
    return sorted(set(fails)), sorted(set(warns))


def check_folder(folder: Path) -> dict[str, tuple[list[str], list[str]]]:
    """Claim check results for every CV and letter HTML in an application folder."""
    supported, advert = sources(folder)
    employer = folder.name.split(",")[0]
    return {
        p.name: check_file(p, supported, advert, _cfg.get("claim_rules", []), employer)
        for p in sorted(folder.glob(f"{NAME} - *.html"))
    }


def main() -> None:
    from .check_docs import find  # imported here: check_docs imports this module

    if len(sys.argv) < 2:
        sys.exit(__doc__)
    bad = False
    for name in sys.argv[1:]:
        folder = find(name)
        print(folder.name)
        for f, (fails, warns) in check_folder(folder).items():
            print(f"  {f}: {'OK' if not fails else 'FAIL'}")
            for x in fails:
                print(f"    - {x}")
            for x in warns:
                print(f"    ~ {x}")
            bad |= bool(fails)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
