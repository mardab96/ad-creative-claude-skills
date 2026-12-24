#!/usr/bin/env python3
"""Structural gate for the pack.

History worth keeping: for one release every skill in this pack shared a single
activation sentence, and this validator printed OK the whole time, because it
only asked whether the words "Use when" appeared somewhere in the description.
An auditor later pasted one skill's description verbatim into another and the
gate stayed green. So the checks below assert what actually breaks for a user:
that two skills cannot be told apart, that a section is missing or out of order,
that a worked example carries no numbers and refuses nothing.

This gate passes falsely when a SKILL.md is well-formed and wrong: correct
sections, unique description, numbers in the example, and a decision rule that
does not decide the skill's own question. Structure is checkable; judgement is
not. That is what the grader pass and `selftest.py` are for.

Run:
    python3 scripts/validate-skills.py
"""

from __future__ import annotations

import re
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PLACEHOLDERS = [
    "Add the inputs", "Step one", "Step two", "Step three",
    "Column 1", "Column 2", "Column 3", "TODO", "TBD", "Lorem ipsum",
]

TEMPLATED_PHRASES = [
    "diagnosing, planning, reviewing",
    "asks for help with",
    "provides data, screenshots",
    "needs an approval-ready diagnosis",
    "Can you check this",
    # The exact template this pack shipped once and had to unpick.
    "use the supplied evidence, run the workflow above",
    "produce the skill-specific rubric or diagnostic table",
    "the next decision could change hero copy",
    "write compelling ad copy that converts",
]

REQUIRED_SECTIONS = [
    "## Use this skill when",
    "## Required input",
    "## Analysis workflow",
    "## Decision rules",
    "## Output format",
    "## Practical example",
    "## Guardrails",
]

# A worked example has to show the skill declining something, or it teaches the
# model that every input yields a confident answer.
#
# History: this gate used to be a word list. An auditor replaced a worked
# example with "CTR fell forty per cent. It is tired. Cut it today. Expect a 2x
# lift within 7 days. Nothing is missing from this read." That example violates
# the pack's own verdict rule, invents a result and denies its own gaps, and it
# passed, on the word "missing". So the gate now wants two things in the same
# example: a word from the list below, AND a cited threshold key, so the refusal
# has to name the rule it is refusing under rather than merely sounding careful.
REFUSAL_MARKERS = [
    "not conclude", "cannot conclude", "inconclusive", "unknown", "hypothesis",
    "assumption", "small sample", "missing", "not supplied", "unverified",
    "out of scope", "does not run", "not measured", "provisional", "needs_data",
    "not available", "no measurement", "refuse", "declin",
]

# Phrases that read like a refusal but assert completeness. Their presence in a
# worked example is a failure regardless of what else is in it.
FALSE_REFUSALS = [
    "nothing is missing",
    "no data is missing",
    "nothing else is needed",
    "no caveats",
]

# Trigger clauses this similar are a routing coin flip.
TRIGGER_OVERLAP_LIMIT = 0.60

MIN_WORDS = 280
MIN_WORKFLOW_STEPS = 5

STOP = {
    "use", "when", "a", "an", "the", "is", "are", "or", "and", "to", "of", "on",
    "in", "for", "with", "that", "this", "it", "its", "as", "at", "by", "be",
    "has", "have", "does", "do", "not", "no", "you", "your", "someone", "nobody",
    "ad", "ads", "creative", "copy", "skill", "them", "their", "one", "two", "if", "into",
}


def section(text: str, heading: str) -> str:
    match = re.search(rf"## {re.escape(heading)}\n(.*?)(?=\n## |\Z)", text, re.S)
    return match.group(1).strip() if match else ""


def description_of(text: str) -> str:
    if not text.startswith("---"):
        return ""
    frontmatter = text.split("---", 2)[1] if text.count("---") >= 2 else ""
    for line in frontmatter.splitlines():
        if line.startswith("description:"):
            return line[len("description:"):].strip()
    return ""


BOUNDARY_OPENERS = ["boundary against", "not for", "platform-agnostic", "this skill reads"]


def trigger_clause(description: str) -> str:
    """The half of the description Claude routes on, minus the boundary clause.

    The boundary sentence exists to SEPARATE two skills, so scoring it as
    trigger text can penalise the disambiguation. Measured on this pack on
    2026-08-30, excluded versus included: fatigue read against test readout
    22% versus 57%, fatigue read against brief 15% versus 30%. Excluding the
    boundary is what keeps those pairs comfortably apart.

    It is not a free win and the honest note is that it does not always help.
    On the one genuinely close pair, fatigue read against losing-ad diagnosis,
    the numbers are 56% excluded and 60% included, so exclusion moves that pair
    only four points and it sits four points under the limit either way. That
    pair is close because the two skills really do answer adjacent questions;
    the fix for it is an input-shaped discriminator in the trigger clause, not
    a change to how the metric is computed.

    `overlap()` divides by the SMALLER token set on purpose, which is the
    conservative choice: it catches a short trigger clause wholly contained in
    a long one, at the cost of scoring a terse skill against a verbose one
    higher than a symmetric measure would.

    An earlier version of this docstring quoted 53% and 22% for the close pair
    and claimed exclusion took it from a near-miss to comfortable. That was
    never measured and an auditor found it false. Numbers in a docstring go
    stale in a way the code does not, so if you change the descriptions,
    re-measure or delete the figures.
    """
    lowered = description.lower()
    idx = lowered.find("use when")
    clause = lowered[idx:] if idx != -1 else lowered
    cut = len(clause)
    for opener in BOUNDARY_OPENERS:
        found = clause.find(opener)
        if found != -1:
            cut = min(cut, found)
    return clause[:cut]


def tokens(clause: str) -> set[str]:
    words = re.findall(r"[a-z]+", clause)
    return {w for w in words if w not in STOP and len(w) > 2}


def overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))



# --- pack-specific gates -----------------------------------------------------
# Added for the ad-creative pack. Two failures these exist for:
#   1. A skill restating a threshold value as prose. The number then drifts on
#      the next edit and two skills disagree while both look authoritative.
#   2. A skill citing `../references/...` or `../scripts/...` that the install
#      command never copies. A folder count says nothing about whether the
#      paths inside a SKILL.md resolve.

# Threshold values must appear in references/ad-creative-thresholds.md and NOWHERE else as
# a bare number next to their own subject. The list of protected values is built
# from the thresholds file at run time rather than typed here.
#
# It used to be a hand-written dict, and that failed three ways at once, all
# found by an auditor on 2026-08-30: it guarded 16 of about 45 values, it still
# carried an entry whose key had been deleted, and it matched by plain substring,
# so "twenty-five per cent", "three point zero" and "20000 impressions" all
# walked past it. A copy of a list is a second home for it, which is the exact
# thing the rule forbids everywhere else in this pack.

NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
    "twenty": "20", "twenty-five": "25", "thirty": "30", "forty": "40",
    "fifty": "50", "sixty": "60", "seventy": "70", "ninety": "90",
    "hundred": "100", "thousand": "1000",
}


def normalise(text: str) -> str:
    """Fold the ways the same number can be written into one form.

    Handles: thousands separators, spelled-out numerals, "per cent" / "percent"
    / "%", and "point" as a decimal separator. The point is that a value cannot
    be smuggled past the gate by writing it out in words.
    """
    lowered = text.lower()
    lowered = re.sub(r"(?<=\d),(?=\d{3})", "", lowered)
    lowered = lowered.replace("per cent", "%").replace("percent", "%")
    # Longest key first: "twenty-five" must be substituted before "twenty",
    # otherwise \btwenty\b matches inside "twenty-five" (hyphen is a word
    # boundary) and "twenty-five per cent" becomes "20-5 %" instead of "25%".
    # Caught 2026-08-30: the dict-order iteration let a compound number get
    # torn apart by its own prefix before the compound entry ever ran.
    for word, digit in sorted(NUMBER_WORDS.items(), key=lambda kv: -len(kv[0])):
        lowered = re.sub(rf"\b{re.escape(word)}\b", digit, lowered)
    # "20 thousand" -> "20000", after the word pass has turned "twenty" into 20.
    # Without this, "twenty thousand impressions" fired against the wrong key,
    # which flags the line for a human but names the wrong owner.
    lowered = re.sub(r"\b(\d+) 1000\b", lambda m: str(int(m.group(1)) * 1000), lowered)
    lowered = re.sub(r"\b(\d+) 100\b", lambda m: str(int(m.group(1)) * 100), lowered)
    lowered = re.sub(r"\b(\d+) point (\d+)\b", r"\1.\2", lowered)
    # Protected values are written adjacent to their sign ("25%"), but prose
    # writes "25 per cent" / "25 %", which becomes "25 %" up to this point and
    # never matches. Collapse the gap so both forms fold to the same string.
    # Caught 2026-08-30: 12 of 27 protected values are percentages, and this
    # gap let a restated threshold through as long as it kept the space.
    lowered = re.sub(r"(?<=\d)\s+%", "%", lowered)
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered


def value_restated(value: str, normalised: str) -> bool:
    """True if `value` appears in `normalised` as its own number, not as a
    substring of a bigger one.

    Plain substring matching (`value in normalised`) collides once digits sit
    next to each other with no separator, which the digit/`%` space-collapse
    in `normalise()` now produces on purpose: "0.250 per cent" normalises to
    "0.250%", and the protected value "50%" is a literal substring of it
    ("0.2[50%]"). Caught 2026-08-30 while fixing the space-collapse bug in the
    same function: the fix that closed one false negative opened a false
    positive next to it. A leading digit boundary is enough, since every
    protected value in this pack either starts with a digit or is not a
    number at all.
    """
    if value[0].isdigit():
        return re.search(r"(?<!\d)" + re.escape(value), normalised) is not None
    return value in normalised


def without_transcripts(text: str) -> str:
    """Drop fenced blocks before checking for restated values.

    A fenced block in a worked example is a TRANSCRIPT: it is what a script
    printed, and a script prints threshold values because it read them from
    ad-creative-thresholds.md. Requiring a transcript to cite a key instead of showing the
    number would mean falsifying the transcript, which is the opposite of what
    the rest of this file enforces. Prose outside the fences is still checked.
    """
    return re.sub(r"```.*?```", " ", text, flags=re.S)


def protected_values(thresholds_text: str) -> dict[str, str]:
    """Every bolded value in the thresholds table that carries a UNIT.

    Unit-bearing only, deliberately. A bare number cannot be protected without
    firing on unrelated prose: the first version of this flagged "9:16" as a
    restatement of a 16-item threshold, and a fourteen-day free trial in a
    worked example as a restatement of the fatigue window. A figure without a
    unit is not identifiable as a threshold, so it is left to the reviewer.

    "days" is excluded from the unit list for the same reason: trial lengths,
    windows and lag periods all count days and the collisions outnumber the
    catches.

    A bolded rule stated in words ("one changed element per variant pair") is a
    sentence, not a figure, and is not protected either.
    """
    units = (
        r"%|characters|words|conversions|link clicks|impressions|variants|"
        r"angles|formats|distinct headlines|pinned assets|seconds"
    )
    protected: dict[str, str] = {}
    for match in re.finditer(
        r"^\|\s*`([a-z_]+\.[a-z_]+)`\s*\|\s*\*\*(.+?)\*\*", thresholds_text, re.M
    ):
        key, value = match.group(1), match.group(2)
        for figure in re.findall(rf"\d[\d,]*(?:\.\d+)?\s*(?:{units})", value):
            protected.setdefault(normalise(figure.strip()), key)
    return protected

def pack_gates(paths, root):
    problems = []
    thresholds = root / "references" / "ad-creative-thresholds.md"
    if not thresholds.exists():
        return ["references/ad-creative-thresholds.md is missing; every skill cites it"]
    # Parse the KEY COLUMN of the tables, not the whole file. Reading the whole
    # file made a deleted key stay "known" for as long as any row's prose
    # mentioned it, which is exactly what the row replacing a key does: it says
    # what it replaced and why. Caught on 2026-08-30, when AGENTS.md was still
    # citing `coverage.stale_library_days` and this gate passed, because the row
    # for `coverage.stale_spend_share` names the old key in its notes.
    known_keys = {
        m.group(1)
        for m in re.finditer(
            r"^\|\s*`([a-z_]+\.[a-z_]+)`\s*\|", thresholds.read_text(encoding="utf-8"), re.M
        )
    }
    protected = protected_values(thresholds.read_text(encoding="utf-8"))
    if len(protected) < 15:
        problems.append(
            f"only {len(protected)} protected values parsed from the thresholds "
            "table; the bolded-value format has changed and this gate is blind"
        )
    if len(known_keys) < 30:
        problems.append(
            f"only {len(known_keys)} threshold keys parsed from the key column; "
            "the table format has changed and this gate is no longer reading it"
        )

    for path in paths:
        text = path.read_text(encoding="utf-8")
        rel = str(path.relative_to(root))

        # Every relative path a skill cites has to resolve on disk.
        for cited in set(re.findall(r"`(\.\./[A-Za-z0-9_./-]+)`", text)):
            if not (path.parent / cited).resolve().exists():
                problems.append(f"{rel}: cites {cited} which does not resolve on disk")

        # Threshold keys have to exist in the thresholds file.
        for key in set(re.findall(r"`([a-z_]+\.[a-z_]+)`", text)):
            if key in known_keys:
                continue
            if key.split(".")[-1] in {"py", "md", "csv", "sh", "json"}:
                continue
            problems.append(f"{rel}: cites unknown threshold key `{key}`")

        # Protected values must not be restated outside ad-creative-thresholds.md.
        normalised = normalise(without_transcripts(text))
        for value, owner in protected.items():
            if value_restated(value, normalised):
                problems.append(
                    f"{rel}: restates the value '{value}', which belongs to "
                    f"`{owner}` in references/ad-creative-thresholds.md. Cite the key instead"
                )

    # The same checks on every OTHER document in the pack. The glob above is
    # `*/SKILL.md`, so until this ran an auditor could append a key that does
    # not exist to AGENTS.md or README.md and the gate stayed green.
    # Required in the repo: absence is a failure. The references are copied by
    # the documented install; AGENTS.md is the contributor guide and stays in the
    # clone, so this validator is run from the clone, not from ~/.claude/skills.
    required = [root / "AGENTS.md", root / "references" / "ad-creative-output-standard.md"]
    # Repo documentation: present in the repository, deliberately NOT copied by
    # the install command, so absence here means the validator is being run from
    # an installed tree rather than from the repo, and is not a defect.
    optional = [
        root / "README.md",
        root / "CHANGELOG.md",
        *sorted((root / "examples").glob("*.md")),
    ]
    for path in required:
        if not path.exists():
            problems.append(f"{path.name} is missing and the skills cite it")
    for path in [*required, *optional]:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        rel = str(path.relative_to(root))
        for key in set(re.findall(r"`([a-z_]+\.[a-z_]+)`", text)):
            if key in known_keys:
                continue
            if key.split(".")[-1] in {"py", "md", "csv", "sh", "json", "co", "com"}:
                continue
            problems.append(f"{rel}: cites unknown threshold key `{key}`")
        for cited in set(re.findall(r"`(\.\./[A-Za-z0-9_./-]+)`", text)):
            if not (path.parent / cited).resolve().exists():
                problems.append(f"{rel}: cites {cited} which does not resolve on disk")
        # Three exemptions, each for a stated reason rather than convenience.
        # CHANGELOG.md: recording what a value used to be is its job.
        # README.md: it is the document a reader meets before they have any keys
        #   to follow, so identifiers would make it worse, not more rigorous.
        # examples/: a worked example teaches by putting the observation and the
        #   rule side by side ("the lowest share is 15.9%, above the 15% floor").
        #   Replacing the second number with a key removes the comparison that is
        #   the whole point of the document.
        # The drift these exemptions let in is covered elsewhere: selftest.py
        # asserts every transcript line and every figure-in-context in the worked
        # example against what the scripts, which read ad-creative-thresholds.md at run time,
        # actually print. That is a real gate, but it covers the example and not
        # the README, so a stale figure in the README is a known blind spot.
        exempt = path.name in {"CHANGELOG.md", "README.md"} or path.parent.name == "examples"
        if not exempt:
            normalised = normalise(without_transcripts(text))
            for value, owner in protected.items():
                if value_restated(value, normalised):
                    problems.append(
                        f"{rel}: restates the value '{value}', which belongs to "
                        f"`{owner}` in references/ad-creative-thresholds.md. Cite the key instead"
                    )

    # A threshold nobody cites is either dead weight or a rule somebody meant to
    # apply and forgot to wire in. Both are worth failing on, because the second
    # one looks exactly like the first from the outside.
    cited: set[str] = set()
    for path in [*paths, root / "AGENTS.md", root / "README.md"]:
        if path.exists():
            cited |= set(re.findall(r"`([a-z_]+\.[a-z_]+)`", path.read_text(encoding="utf-8")))
    for key in sorted(known_keys - cited):
        problems.append(
            f"references/ad-creative-thresholds.md defines `{key}` and no skill, AGENTS.md or "
            "README.md cites it. Wire it in or delete it"
        )

    return problems


def main() -> int:
    errors: list[str] = []
    descriptions: dict[str, str] = {}
    triggers: dict[str, set[str]] = {}

    paths = sorted(ROOT.glob("*/SKILL.md"))
    if not paths:
        print("No SKILL.md files found; is this the pack root?")
        return 2

    for path in paths:
        text = path.read_text(encoding="utf-8")
        rel = str(path.relative_to(ROOT))
        slug = path.parent.name

        for token in PLACEHOLDERS:
            if token in text:
                errors.append(f"{rel}: placeholder token: {token}")
        for phrase in TEMPLATED_PHRASES:
            if phrase in text:
                errors.append(f"{rel}: templated phrase: {phrase}")

        # Sections present, and in the documented order.
        positions = []
        for heading in REQUIRED_SECTIONS:
            idx = text.find(heading)
            if idx == -1:
                errors.append(f"{rel}: missing section: {heading}")
            else:
                positions.append((idx, heading))
        ordered = [h for _, h in sorted(positions)]
        expected = [h for h in REQUIRED_SECTIONS if h in ordered]
        if ordered != expected:
            errors.append(
                f"{rel}: sections out of order: {' then '.join(h[3:] for h in ordered)}"
            )

        description = description_of(text)
        if not description:
            errors.append(f"{rel}: no description in frontmatter")
        else:
            if "Use when" not in description:
                errors.append(f"{rel}: description needs an activation phrase with 'Use when'")
            descriptions[slug] = description
            triggers[slug] = tokens(trigger_clause(description))

        name_match = re.search(r"^name:\s*(\S+)", text, re.M)
        if name_match and name_match.group(1) != slug:
            errors.append(
                f"{rel}: frontmatter name '{name_match.group(1)}' does not match folder '{slug}'"
            )

        steps = re.findall(r"^\d+\.\s+", section(text, "Analysis workflow"), re.M)
        if len(steps) < MIN_WORKFLOW_STEPS:
            errors.append(
                f"{rel}: analysis workflow has {len(steps)} steps, needs {MIN_WORKFLOW_STEPS}"
            )

        example = section(text, "Practical example")
        if not re.search(r"\d", example):
            errors.append(
                f"{rel}: practical example contains no number. An example without data "
                "teaches the model to answer without data"
            )
        example_lower = example.lower()
        if not any(marker in example_lower for marker in REFUSAL_MARKERS):
            errors.append(
                f"{rel}: practical example never declines anything. It must show what "
                "the skill refuses to conclude from the input given"
            )
        elif not re.search(r"`[a-z_]+\.[a-z_]+`", example):
            errors.append(
                f"{rel}: practical example uses refusal language but cites no threshold "
                "key. A refusal has to name the rule it refuses under, or it is a "
                "careful-sounding sentence rather than a gate"
            )
        for phrase in FALSE_REFUSALS:
            if phrase in example_lower:
                errors.append(
                    f"{rel}: practical example asserts completeness ({phrase!r}). "
                    "No answer in this pack knows that nothing is missing"
                )

        if len(text.split()) < MIN_WORDS:
            errors.append(f"{rel}: SKILL.md is too short to be useful")

    # Cross-file: two skills a reader or a router cannot tell apart.
    seen: dict[str, str] = {}
    for slug, description in descriptions.items():
        key = re.sub(r"[^a-z ]", "", description.lower())
        if key in seen:
            errors.append(
                f"{slug}: description is identical to {seen[key]}. This is the defect "
                "that made routing arbitrary once already"
            )
        seen[key] = slug

    for a, b in combinations(sorted(triggers), 2):
        score = overlap(triggers[a], triggers[b])
        if score > TRIGGER_OVERLAP_LIMIT:
            errors.append(
                f"{a} and {b}: trigger clauses overlap {score:.0%} "
                f"(limit {TRIGGER_OVERLAP_LIMIT:.0%}). Claude would be guessing between "
                "them; give at least one a boundary clause naming the other"
            )

    errors.extend(pack_gates(paths, ROOT))

    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} problem(s) across {len(paths)} skills")
        return 1
    print(f"OK: {len(paths)} skills passed validation")
    return 0


if __name__ == "__main__":
    sys.exit(main())
