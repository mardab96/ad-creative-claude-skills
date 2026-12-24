#!/usr/bin/env python3
"""Structural self-test for the two helper scripts and the worked example.

The point of this file is that it computes the same quantities a SECOND time,
by a different route, and asserts the scripts agree. A test that calls the
script and checks the script's own output against itself proves only that the
script is deterministic. So:

  - the fatigue window arithmetic is re-summed here from the raw CSV;
  - the two-proportion z is re-derived here as a chi-square on the 2x2 table,
    which is a different algebraic route to the same number, and the two are
    asserted equal;
  - the minimum detectable difference is recomputed from the pooled standard
    error and compared with what the script printed;
  - the thresholds are re-parsed here from `references/ad-creative-thresholds.md` and
    asserted equal to the values written into THIS file, so that a value
    changed in the thresholds file turns this suite red rather than silently
    changing both the script and its test together.

It also asserts the failure paths, not just the happy ones: an input that
cannot carry an answer must produce a refusal, and a refusal must not look like
a pass.

Run:
    python3 scripts/selftest.py
"""

from __future__ import annotations

import csv
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
DAILY = EX / "sample-creative-daily.csv"
DAILY_LOW = EX / "sample-creative-daily-lowvolume.csv"
DAILY_SAT = EX / "sample-creative-daily-saturation.csv"
TEST = EX / "sample-creative-test.csv"
TEST_SMALL = EX / "sample-test-small-sample.csv"
TEST_LARGE = EX / "sample-test-large-sample.csv"
TEST_SKEW = EX / "sample-test-skewed-delivery.csv"
TEST_MONEY = EX / "sample-test-money-winner.csv"
TEST_NO_SPEND = EX / "sample-test-no-spend.csv"
WORKED = EX / "worked-example-fatigue-and-test.md"
THRESHOLDS = ROOT / "references" / "ad-creative-thresholds.md"

Z_95 = 1.959964


def normal_cdf(z: float) -> float:
    """The standard normal CDF from math.erf.

    Deliberately NOT statistics.NormalDist, which is the route test_readout.py
    takes. A critical value is checked here by pushing it FORWARD through this
    CDF and asserting the tail area is the alpha it claims, which is a genuinely
    different computation from inverting the CDF.
    """
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def sidak_z(alpha: float, comparisons: int) -> float:
    """Corrected two-sided critical value, found by bisection on normal_cdf.

    Bisection on the forward CDF is the independent route to the number
    test_readout.py gets from NormalDist().inv_cdf. If the two disagree the
    suite goes red, which is the point.
    """
    per = alpha if comparisons <= 1 else 1 - (1 - alpha) ** (1 / comparisons)
    target = 1 - per / 2
    low, high = 0.0, 10.0
    for _ in range(200):
        mid = (low + high) / 2
        if normal_cdf(mid) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        failures.append(message)


def run(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True
    )
    return proc.returncode, proc.stdout + proc.stderr


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# --- 0. The thresholds file is the single home of every number ---------------
#
# Both scripts parse this file at run time. If they only agreed with each other
# the pack's central claim would be untestable, so this block re-parses the
# file independently and asserts the values are the ones this suite was written
# against. Changing a number in ad-creative-thresholds.md turns this red on purpose: the
# maintainer must then update the expectations here and re-run the examples.

def parse_thresholds(path: Path) -> dict[str, str]:
    cells: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.lstrip().startswith("|"):
            continue
        parts = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(parts) < 2:
            continue
        match = re.fullmatch(r"`([a-z_]+\.[a-z_]+)`", parts[0])
        if match:
            cells[match.group(1)] = parts[1]
    return cells


def number(cells: dict[str, str], key: str, index: int = 0) -> float | None:
    if key not in cells:
        return None
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", cells[key])
    if len(found) <= index:
        return None
    return float(found[index].replace(",", ""))


cells = parse_thresholds(THRESHOLDS)
EXPECTED = {
    ("test.volume_floor", 0): 50.0,
    ("test.click_floor", 0): 300.0,
    ("test.material_gap", 0): 20.0,
    ("test.statistical_gate", 0): 95.0,
    ("test.impression_share_skew", 0): 15.0,
    ("test.concurrent_variant_cap", 0): 4.0,
    ("test.min_runtime", 0): 14.0,
    ("money.relevance_floor", 0): 10.0,
    ("money.budget_step_cap", 0): 20.0,
    ("fatigue.window", 0): 14.0,
    ("fatigue.volume_floor", 0): 20000.0,
    ("fatigue.ctr_decline_flag", 0): 25.0,
    ("fatigue.frequency_rise_flag", 0): 40.0,
    ("fatigue.saturation_flag", 0): 30.0,
    ("fatigue.saturation_flag", 1): 20.0,
    ("fatigue.frequency_ceiling", 0): 3.0,
    ("fatigue.cpm_rise_flag", 0): 20.0,
    ("fatigue.refresh_floor", 0): 7.0,
}
for (key, index), expected in EXPECTED.items():
    got = number(cells, key, index)
    check(
        got == expected,
        f"ad-creative-thresholds.md {key}[{index}] reads {got}, this suite and the worked "
        f"example were written against {expected}",
    )

# --- 0b. No script may restate a threshold VALUE in its own docstring --------
#
# The pack's rule is that a value lives in ad-creative-thresholds.md and everything else
# cites the key. A number typed into a docstring is a second copy, and the two
# drift the moment one is edited: that is exactly how test.volume_floor came to
# say 100 across a fortnight while every script applied 50. This gate is
# CLASS-level rather than a list of the phrases that happened to be wrong: it
# takes every value in the thresholds table, renders it the way a docstring
# would, and asserts no script docstring contains it.

def module_docstring(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    start = text.index('"""')
    return text[start + 3 : text.index('"""', start + 3)]


def value_renderings(cell: str) -> set[str]:
    """The ways a threshold's numbers would be typed into prose."""
    forms: set[str] = set()
    for raw in re.findall(r"\d[\d,]*(?:\.\d+)?", cell):
        value = float(raw.replace(",", ""))
        forms.add(f"{value:.0f}%")
        if value >= 1000:
            forms.add(f"{value:,.0f}")
        if value != int(value) or value >= 10:
            forms.add(f"{value:,.0f} days")
            forms.add(f"{value:,.0f} conversions")
            forms.add(f"{value:,.0f} link clicks")
            forms.add(f"{value:,.0f} impressions")
        if value == int(value) and value >= 3:
            forms.add(f"{value:.1f} impressions per person")
    return forms


for script in [ROOT / "scripts" / "test_readout.py", ROOT / "scripts" / "fatigue_curve.py"]:
    doc = module_docstring(script)
    for key, cell in cells.items():
        for rendering in value_renderings(cell):
            check(
                rendering not in doc,
                f"{script.name} restates the value of `{key}` in its docstring "
                f"as {rendering!r}. Name the key and let the run-time "
                f"`resolved:` line carry the number, or the docstring and "
                f"ad-creative-thresholds.md will disagree without either looking wrong.",
            )

# And the scripts must resolve the same values, printed in their own header.
code, resolved_fatigue = run(["scripts/fatigue_curve.py", str(DAILY)])
for fragment in [
    "fatigue.window=14d",
    "fatigue.volume_floor=20,000",
    "fatigue.ctr_decline_flag=25%",
    "fatigue.frequency_rise_flag=40%",
    "fatigue.saturation_flag=30%/20%",
    "fatigue.frequency_ceiling=3.0",
    "fatigue.cpm_rise_flag=20%",
    "fatigue.refresh_floor=7d",
]:
    check(fragment in resolved_fatigue, f"fatigue_curve.py did not resolve {fragment}")

code, resolved_test = run(["scripts/test_readout.py", str(TEST)])
for fragment in [
    "test.volume_floor=50",
    "test.click_floor=300",
    "test.material_gap=20%",
    "test.statistical_gate=95% (z=1.9600)",
    "test.impression_share_skew=15%",
    "test.concurrent_variant_cap=4",
    "test.min_runtime=14d",
    "money.relevance_floor=10%",
    "money.budget_step_cap=20%",
]:
    check(fragment in resolved_test, f"test_readout.py did not resolve {fragment}")

# A missing thresholds file must stop the run loudly, not fall back to a default.
# This runs against a throwaway copy of the two scripts, never by moving the real
# references/ad-creative-thresholds.md. That file is read at the same moment by
# validate-skills.py and by any second run of this suite in the same folder; an
# earlier version of this block renamed it for a few seconds and made both fail
# at random. Each script finds its thresholds through its own location, so the
# copy in the throwaway folder looks for the file there and cannot see the real one.
with tempfile.TemporaryDirectory(prefix="ad-creative-selftest-") as _iso_dir:
    _iso = Path(_iso_dir)
    (_iso / "scripts").mkdir()
    (_iso / "references").mkdir()
    for _name in ("test_readout.py", "fatigue_curve.py"):
        shutil.copy2(ROOT / "scripts" / _name, _iso / "scripts" / _name)

    def run_without_thresholds(script: str, csv_path: Path) -> tuple[int, str]:
        proc = subprocess.run(
            [sys.executable, str(_iso / "scripts" / script), str(csv_path)],
            cwd=_iso, capture_output=True, text=True,
        )
        return proc.returncode, proc.stdout + proc.stderr

    code, out = run_without_thresholds("test_readout.py", TEST)
    check(code != 0, "test_readout.py ran without a thresholds file")
    check("cannot read thresholds file" in out, "test_readout.py did not name the missing thresholds file")
    code, out = run_without_thresholds("fatigue_curve.py", DAILY)
    check(code != 0, "fatigue_curve.py ran without a thresholds file")
    check("cannot read thresholds file" in out, "fatigue_curve.py did not name the missing thresholds file")


# --- 0c. AGENTS.md's "Where the arithmetic lives" list must match reality ----
#
# Each script prints every threshold key it actually resolved on its own
# `resolved:` line (`resolved_fatigue` / `resolved_test`, captured above).
# AGENTS.md's "Where the arithmetic lives" section names the same keys in
# prose, for a reader who will never run the script. Nothing forces the two
# lists to move together, and they drifted silently: an auditor found
# AGENTS.md three keys short of what scripts/test_readout.py actually reads on
# 2026-08-30 -- `test.concurrent_variant_cap`, `test.min_runtime` and
# `money.budget_step_cap` were all resolved by the script and named nowhere in
# the doc, three lines under a comment that already warned this list goes
# stale. This check reads the `resolved:` line rather than the script source,
# so it catches drift the same way a human maintaining AGENTS.md by hand
# would: by running the script and comparing what it printed.
agents_text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
arithmetic_match = re.search(
    r"## Where the arithmetic lives\n(.*?)(?=\n## |\Z)", agents_text, re.S
)
check(arithmetic_match is not None, "AGENTS.md has no 'Where the arithmetic lives' section")
arithmetic_text = arithmetic_match.group(1) if arithmetic_match else ""

for script_name, resolved_line in [
    ("fatigue_curve.py", resolved_fatigue),
    ("test_readout.py", resolved_test),
]:
    # Lazy match up to the first backtick-then-period: that is where the key
    # list ends and the rest of the bullet's prose begins. Matching to the
    # next blank line instead would also sweep in unrelated keys mentioned
    # later in the same bullet, such as `fatigue.verdict_rule`, which this
    # script never reads and AGENTS.md is right to mention anyway.
    bullet = re.search(
        rf"runs `scripts/{re.escape(script_name)}`, which\s+reads(.*?`)\.",
        arithmetic_text,
        re.S,
    )
    check(bullet is not None, f"AGENTS.md names no key list for scripts/{script_name}")
    documented = set(re.findall(r"`([a-z_]+\.[a-z_]+)`", bullet.group(1))) if bullet else set()
    actual = set(re.findall(r"([a-z_]+\.[a-z_]+)=", resolved_line))
    missing = actual - documented
    stale = documented - actual
    check(
        not missing,
        f"AGENTS.md's 'Where the arithmetic lives' section is missing "
        f"{sorted(missing)} for scripts/{script_name}, which the script's own "
        f"`resolved:` line shows it reads",
    )
    check(
        not stale,
        f"AGENTS.md's 'Where the arithmetic lives' section names "
        f"{sorted(stale)} for scripts/{script_name}, which the script's own "
        f"`resolved:` line shows it does NOT read",
    )


# --- 1. Independent recomputation of the fatigue windows ---------------------

rows = read(DAILY)
check(len(rows) == 28, f"sample-creative-daily.csv has {len(rows)} rows, expected 28")

prior, current = rows[:14], rows[14:]


def total(block: list[dict], field: str) -> float:
    return sum(float(r[field]) for r in block)


ctr_prior = total(prior, "link_clicks") / total(prior, "impressions")
ctr_current = total(current, "link_clicks") / total(current, "impressions")
ctr_change = (ctr_current - ctr_prior) / ctr_prior

cpm_prior = total(prior, "spend") / total(prior, "impressions") * 1000
cpm_current = total(current, "spend") / total(current, "impressions") * 1000
cpm_change = (cpm_current - cpm_prior) / cpm_prior

spend_change = (total(current, "spend") - total(prior, "spend")) / total(prior, "spend")

freq_current = total(current, "impressions") / 123727
freq_prior = total(prior, "impressions") / 127540
freq_change = (freq_current - freq_prior) / freq_prior

# The sample is built so the CTR flag fires and no second signal does. If that
# stops being true the worked example stops teaching what it claims to teach.
check(ctr_change <= -0.25, f"sample CTR change is {ctr_change:.3f}, should fire the 25% flag")
check(freq_current < 3.0, f"sample current frequency is {freq_current:.2f}, should stay clear of the ceiling")
check(freq_change < 0.40, f"sample frequency change is {freq_change:.3f}, should stay clear of the 40% rise flag")
check(cpm_change >= 0.20, f"sample CPM change is {cpm_change:.3f}, should fire the 20% flag")
check(
    spend_change > 0.20,
    f"sample spend change is {spend_change:.3f}; the worked example's `low` "
    f"confidence label depends on spend moving inside the window",
)
check(
    total(current, "impressions") >= 20000 and total(prior, "impressions") >= 20000,
    "sample-creative-daily.csv no longer clears fatigue.volume_floor in both windows",
)

code, out = run(["scripts/fatigue_curve.py", str(DAILY), "--window-reach", "123727,127540"])
check(code == 0, f"fatigue_curve.py exited {code}")
check("fatigue.ctr_decline_flag    FIRED" in out, "CTR flag did not fire in script output")
check("fatigue.frequency_rise_flag clear" in out, "frequency rise flag did not read clear in script output")
check("fatigue.frequency_ceiling   clear" in out, "frequency ceiling did not read clear in script output")
check("fatigue.cpm_rise_flag       FIRED" in out, "CPM flag did not fire in script output")
check(
    "fatigue.saturation_flag     not computable" in out,
    "saturation flag must be printed as not computable, never omitted, when new "
    "reach is absent from the input",
)
check(
    "fatigue.refresh_floor: NOT CHECKED" in out,
    "without --last-edit the script must say the refresh floor was not checked",
)

# The script's own printed numbers must match this file's independent maths.
printed_ctr = re.search(r"link CTR\s+([\d.]+)\s+([\d.]+)\s+(-?[\d.]+)%", out)
check(printed_ctr is not None, "could not parse the link CTR row from script output")
if printed_ctr:
    check(
        abs(float(printed_ctr.group(3)) / 100 - ctr_change) < 0.002,
        f"script CTR change {printed_ctr.group(3)}% disagrees with recomputed {ctr_change * 100:.1f}%",
    )
    check(
        abs(float(printed_ctr.group(1)) - ctr_current) < 0.0002,
        "script current CTR disagrees with recomputed value",
    )

printed_freq = re.search(r"frequency\s+([\d.]+)\s+([\d.]+)\s+(-?[\d.]+)%", out)
check(printed_freq is not None, "could not parse the frequency row from script output")
if printed_freq:
    check(
        abs(float(printed_freq.group(1)) - freq_current) < 0.02,
        "script current frequency disagrees with recomputed value",
    )
    check(
        abs(float(printed_freq.group(2)) - freq_prior) < 0.02,
        "script prior frequency disagrees with recomputed value",
    )
    check(
        abs(float(printed_freq.group(3)) / 100 - freq_change) < 0.005,
        "script frequency change disagrees with recomputed value",
    )

printed_spend = re.search(r"spend\s+([\d,.]+)\s+([\d,.]+)\s+(-?[\d.]+)%", out)
check(printed_spend is not None, "could not parse the spend row from script output")
if printed_spend:
    check(
        abs(float(printed_spend.group(3)) / 100 - spend_change) < 0.005,
        "script spend change disagrees with recomputed value",
    )

# --- 2. The fatigue refusal paths must refuse, and not look like a pass ------

with tempfile.TemporaryDirectory(prefix="ad-creative-selftest-") as _tmp:
    short = Path(_tmp) / "short.csv"
    short.write_text("".join(DAILY.read_text(encoding="utf-8").splitlines(keepends=True)[:16]), encoding="utf-8")
    code, out = run(["scripts/fatigue_curve.py", str(short)])
    check(code == 2, f"truncated input exited {code}, expected 2")
    check("INCONCLUSIVE" in out, "truncated input did not say INCONCLUSIVE")
    check("FIRED" not in out, "truncated input produced a signal it cannot compute")

# fatigue.volume_floor: rates that would fire two signals, on volume that
# forbids any signal from firing at all.
low = read(DAILY_LOW)
low_prior, low_current = low[:14], low[14:]
low_ctr_prior = total(low_prior, "link_clicks") / total(low_prior, "impressions")
low_ctr_current = total(low_current, "link_clicks") / total(low_current, "impressions")
low_ctr_change = (low_ctr_current - low_ctr_prior) / low_ctr_prior
low_freq_prior = total(low_prior, "impressions") / total(low_prior, "reach")
low_freq_current = total(low_current, "impressions") / total(low_current, "reach")
low_freq_change = (low_freq_current - low_freq_prior) / low_freq_prior
check(
    low_ctr_change <= -0.25,
    f"low-volume sample CTR change is {low_ctr_change:.3f}; it must be steep "
    f"enough to fire the flag, or the volume floor is not what is stopping it",
)
check(
    low_freq_change >= 0.40,
    f"low-volume sample frequency change is {low_freq_change:.3f}; it must be "
    f"steep enough to fire the rise flag, or the volume floor is not what is "
    f"stopping it",
)
check(
    total(low_current, "impressions") < 20000 and total(low_prior, "impressions") < 20000,
    "low-volume sample no longer sits under fatigue.volume_floor",
)

code, out = run(["scripts/fatigue_curve.py", str(DAILY_LOW)])
check(code == 2, f"low-volume input exited {code}, expected 2")
check("BLOCKED: fatigue.volume_floor" in out, "low-volume input did not name the volume floor")
check("FIRED" not in out, "a signal fired below fatigue.volume_floor")
check(
    out.count("not evaluated: under fatigue.volume_floor") == 5,
    "all five signals must be printed as not evaluated below the volume floor",
)
check(
    "do not report the creative as healthy" in out,
    "low-volume refusal must not read as a clean bill of health",
)

# fatigue.refresh_floor must be a real check against a real edit date.
code, out = run(["scripts/fatigue_curve.py", str(DAILY), "--last-edit", "2026-08-14"])
check(code == 2, f"an edit inside the refresh floor exited {code}, expected 2")
check("BLOCKED" in out and "fatigue.refresh_floor" in out, "refresh floor did not block")
check("FIRED" not in out, "signals were computed on a creative inside the refresh floor")
code, out = run(["scripts/fatigue_curve.py", str(DAILY), "--last-edit", "2026-07-19"])
check(code == 0, "an edit before the data start should not block")
check("fatigue.refresh_floor: last creative change 2026-07-19" in out, "refresh floor did not report a clear pass")

# fatigue.saturation_flag: the firing path and the spend-band void, both of
# which are new and would otherwise be asserted nowhere. A signal that has only
# ever been observed NOT firing has not been tested.

sat = read(DAILY_SAT)
sat_prior, sat_current = sat[:14], sat[14:]
sat_spend_change = (
    total(sat_current, "spend") - total(sat_prior, "spend")
) / total(sat_prior, "spend")
sat_new_reach_change = (21500 - 38400) / 38400
check(
    abs(sat_spend_change) <= 0.20,
    f"saturation sample spend moved {sat_spend_change:.3f}, outside the band "
    f"the signal requires, so the run would be void rather than firing",
)
check(
    sat_new_reach_change <= -0.30,
    f"saturation sample new reach change is {sat_new_reach_change:.3f}, it must "
    f"clear the 30% fall",
)
check(
    total(sat_current, "impressions") >= 20000 and total(sat_prior, "impressions") >= 20000,
    "saturation sample must clear fatigue.volume_floor in both windows",
)

code, out = run(
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--new-reach", "21500,38400"]
)
check(code == 0, f"saturation sample exited {code}")
check(
    "fatigue.saturation_flag     FIRED (new reach -44.0%, spend 2.0%)" in out,
    "fatigue.saturation_flag did not fire on new reach down 44% with spend up 2%",
)
check(
    "fatigue.frequency_ceiling   clear" in out,
    "the saturation sample must stay clear of the frequency ceiling, or it is "
    "not demonstrating the broad-prospecting case the signal exists for",
)

# The same shape of new-reach fall, but spend moved 30.8%. This is the case the
# pack's own flagship sample is in, and it is NOT the flag reading clear: the
# fall is there and cannot be told apart from the budget change. The two states
# must be printed differently and only one of them may be treated as evidence.
blocked_new_reach_change = (60000 - 95000) / 95000
check(
    blocked_new_reach_change <= -0.30,
    f"the spend-blocked case has a new-reach change of "
    f"{blocked_new_reach_change:.3f}; it must be steep enough that the flag "
    f"WOULD have fired, or the spend hold is not what is blocking it",
)
check(
    abs(spend_change) > 0.20,
    f"the flagship sample's spend moved {spend_change:.3f}, and it must sit "
    f"outside the 20% band, or this case is not exercising the spend hold",
)

code, out = run(
    [
        "scripts/fatigue_curve.py",
        str(DAILY),
        "--window-reach",
        "123727,127540",
        "--new-reach",
        "60000,95000",
    ]
)
check(code == 0, f"spend-band case exited {code}")
check(
    "fatigue.saturation_flag     BLOCKED BY SPEND HOLD: new reach fell 36.8% "
    "while spend moved 30.8%, outside the 20% band. On the band alone it would "
    "have fired. NOT a clear reading" in out,
    "a 36.8% new-reach fall alongside a 30.8% spend rise must be reported as "
    "blocked by the spend hold, saying so in the signal line, and must state "
    "that the flag would otherwise have fired",
)
check(
    "fatigue.saturation_flag     FIRED" not in out,
    "the saturation flag fired outside its spend band",
)
check(
    "fatigue.saturation_flag     clear" not in out,
    "a signal blocked by the spend hold must never be printed as clear; those "
    "are different states and only one is evidence",
)
check(
    "was BLOCKED BY ITS SPEND-HOLD CONDITION, which is a different state from "
    "the flag reading clear" in out,
    "the run must spell out that a spend-hold block is not a clear reading",
)
check(
    "It may NOT serve as the second signal fatigue.verdict_rule requires" in out,
    "a spend-hold block must be excluded from the verdict rule in the output "
    "itself, not left to be remembered",
)
check(
    "budget optimisation" in out,
    "the spend-hold block must say that spend moving this much is the ordinary "
    "case, or a reader treats the block as a rare accident",
)
check(
    "`BLOCKED BY SPEND HOLD`" in out,
    "the closing paragraph must name the spend-hold state alongside `not "
    "computable` as something that is not a clear reading",
)

# --- 2b. --lifetime-reach does the subtraction the pack now teaches ----------
#
# The docstring used to point at "a reach breakdown or an incremental reach
# report", which is not a report anyone can name in the interface. The method
# is three lifetime-to-date reach readings, subtracted. Recomputed here.

L2, L1, L0 = 130400.0, 108900.0, 70500.0
check(L2 - L1 == 21500.0, "the lifetime readings no longer subtract to the current window's new reach")
check(L1 - L0 == 38400.0, "the lifetime readings no longer subtract to the prior window's new reach")

code, out_lifetime = run(
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--lifetime-reach", f"{L2:.0f},{L1:.0f},{L0:.0f}"]
)
check(code == 0, f"--lifetime-reach exited {code}")
check(
    "new reach from lifetime-to-date readings: current = 130,400 - 108,900 = "
    "21,500, prior = 108,900 - 70,500 = 38,400." in out_lifetime,
    "--lifetime-reach must show the subtraction it performed, not just its "
    "result",
)
check(
    "fatigue.saturation_flag     FIRED (new reach -44.0%, spend 2.0%)" in out_lifetime,
    "--lifetime-reach must reach the same signal state as the equivalent "
    "--new-reach run",
)
# Same numbers by the two routes must produce the same signal line.
_, out_direct = run(
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--new-reach", "21500,38400"]
)
sat_line_lifetime = [l for l in out_lifetime.splitlines() if "fatigue.saturation_flag" in l]
sat_line_direct = [l for l in out_direct.splitlines() if "fatigue.saturation_flag" in l]
check(
    sat_line_lifetime == sat_line_direct,
    "--lifetime-reach and --new-reach disagree on the same underlying numbers",
)

# Two readings cover the current window only, and that must be a refusal to
# compute rather than a figure the reader treats as complete.
code, out = run(
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--lifetime-reach", f"{L2:.0f},{L1:.0f}"]
)
check(code == 0, f"two-reading --lifetime-reach exited {code}")
check(
    "fatigue.saturation_flag     not computable: new reach for the current "
    "window only" in out,
    "two lifetime readings give one window's new reach and the signal is a "
    "change, so the flag must be not computable",
)
check(
    "The prior window's new reach needs a third reading" in out,
    "the two-reading case must name the exact third number that is missing",
)
check(
    "fatigue.saturation_flag     FIRED" not in out
    and "fatigue.saturation_flag     clear" not in out,
    "a half-supplied new reach must not produce a signal state either way",
)

# Lifetime-to-date reach cannot fall. Readings that do are rejected.
code, out = run(
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--lifetime-reach", "100,200,300"]
)
check(code != 0, "lifetime readings that fall over time were accepted")
check(
    "Lifetime-to-date reach cannot fall" in out,
    "the reversed-order refusal must say why the readings are impossible",
)

# Two routes to the same pair of numbers must not both be supplied.
code, out = run(
    [
        "scripts/fatigue_curve.py",
        str(DAILY_SAT),
        "--lifetime-reach",
        "130400,108900,70500",
        "--new-reach",
        "1,2",
    ]
)
check(code != 0, "both new-reach routes were accepted at once")
check(
    "not both" in out,
    "supplying both new-reach routes must be refused in words, not resolved "
    "silently in favour of one",
)


# --- 3. Independent recomputation of the test readout ------------------------

variants = {r["variant"]: r for r in read(TEST)}
check(len(variants) == 4, f"sample-creative-test.csv has {len(variants)} variants, expected 4")


def cvr(row: dict) -> float:
    return float(row["conversions"]) / float(row["link_clicks"])


def pooled_z(row_a: dict, row_b: dict) -> float:
    s_a, n_a = float(row_a["conversions"]), float(row_a["link_clicks"])
    s_b, n_b = float(row_b["conversions"]), float(row_b["link_clicks"])
    pooled = (s_a + s_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    return (s_a / n_a - s_b / n_b) / se


def chi_square_z(row_a: dict, row_b: dict) -> float:
    """The same statistic reached by a different algebraic route.

    A 2x2 chi-square without continuity correction equals the square of the
    pooled two-proportion z. Computing it from the raw cell counts rather than
    from the rates is a genuinely independent check on the arithmetic.
    """
    a = float(row_a["conversions"])
    b = float(row_a["link_clicks"]) - a
    c = float(row_b["conversions"])
    d = float(row_b["link_clicks"]) - c
    n = a + b + c + d
    chi = n * (a * d - b * c) ** 2 / ((a + b) * (c + d) * (a + c) * (b + d))
    return math.sqrt(chi)


def mdd_relative(row_a: dict, row_b: dict, z: float = Z_95) -> float:
    s_a, n_a = float(row_a["conversions"]), float(row_a["link_clicks"])
    s_b, n_b = float(row_b["conversions"]), float(row_b["link_clicks"])
    pooled = (s_a + s_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    return z * se / (s_b / n_b)


def cpa(row: dict) -> float:
    return float(row["spend"]) / float(row["conversions"])


control = variants["control"]
for name in ["hook B price led", "hook C time led", "hook D social proof"]:
    check(
        abs(abs(pooled_z(variants[name], control)) - chi_square_z(variants[name], control)) < 1e-9,
        f"the two independent routes to the z statistic disagree for {name}",
    )

c_gap = (cvr(variants["hook C time led"]) - cvr(control)) / cvr(control)
b_gap = (cvr(variants["hook B price led"]) - cvr(control)) / cvr(control)

# --- 3a. Multiple comparisons, recomputed by an independent route -----------
#
# Two non-control variants read against one control is two comparisons: hook
# D sits under test.volume_floor and is dropped from the compared set before
# this count is taken, the same way test_readout.py drops it.
# The family-wise rate and the corrected critical value are derived here from
# math.erf and a bisection, which is a different computation from the
# NormalDist inversion the script uses.
COMPARISONS = 2
FWER_2 = 1 - 0.95 ** COMPARISONS
Z_SIDAK_2 = sidak_z(0.05, COMPARISONS)
check(
    abs(FWER_2 - 0.0975) < 1e-6,
    f"the family-wise rate for two comparisons recomputes to {FWER_2:.6f}, "
    f"not the 9.75% this suite and the worked example were written against",
)
check(
    abs(normal_cdf(Z_SIDAK_2) - (1 - (1 - 0.95 ** (1 / COMPARISONS)) / 2)) < 1e-9,
    "the corrected critical value does not put the right tail area in the tail; "
    "the bisection and the alpha disagree",
)
check(
    Z_SIDAK_2 > Z_95,
    f"the corrected critical value {Z_SIDAK_2:.4f} must be STRICTER than the "
    f"uncorrected {Z_95:.4f}, or the correction is doing nothing",
)

check(abs(c_gap) >= 0.20, f"hook C gap is {c_gap:.3f}, should clear the material gap")
check(
    abs(pooled_z(variants["hook C time led"], control)) >= Z_SIDAK_2,
    "hook C should clear the statistical gate even AFTER the Sidak correction; "
    "it is the only row in the sample that clears both rate gates",
)
check(abs(b_gap) < 0.20, f"hook B gap is {b_gap:.3f}, should sit inside the material gap")
check(
    abs(pooled_z(variants["hook B price led"], control)) < Z_95,
    "hook B should fail the statistical gate as well as the material gap",
)

# --- 3b. The money gate, on the case the whole fix exists for ---------------
#
# Hook C clears BOTH rate gates and costs 12% more per acquisition. Before
# money.relevance_floor was a gate this row came back as the winner and moved
# budget the wrong way. Recomputed here from spend and conversions directly.
c_cpa_delta = (cpa(variants["hook C time led"]) - cpa(control)) / cpa(control)
check(
    abs(cpa(control) - 100.0) < 1e-9,
    f"the control's cost per acquisition is {cpa(control):.2f}; the worked "
    f"example is written against 100.00",
)
check(
    c_cpa_delta >= 0.10,
    f"hook C's cost per acquisition is {c_cpa_delta * 100:+.1f}% against "
    f"control, and it must be at least 10% WORSE for this sample to teach the "
    f"case it exists for: both rate gates cleared, money.relevance_floor failed",
)
check(
    abs(c_gap) >= 0.20 and abs(pooled_z(variants["hook C time led"], control)) >= Z_SIDAK_2,
    "hook C must still clear both rate gates, or the money gate is not what is "
    "stopping it and the sample proves nothing",
)
check(float(variants["hook D social proof"]["conversions"]) < 50, "hook D should sit under the volume floor")
check(
    min(float(r["impressions"]) for r in variants.values())
    / sum(float(r["impressions"]) for r in variants.values())
    >= 0.15,
    "sample-creative-test.csv must clear test.impression_share_skew, or the "
    "readout is voided before any of the gap teaching happens",
)

code, out = run(["scripts/test_readout.py", str(TEST)])
check(code == 0, f"test_readout.py exited {code}")
check(
    "tie: fails test.material_gap AND test.statistical_gate" in out,
    "hook B was not reported as a tie failing both gates",
)
check(
    "ahead on rate, FAILS money.relevance_floor: costs 12.0% MORE per acquisition"
    in out,
    "hook C clears both rate gates and costs 12% more per acquisition, and the "
    "verdict must name money.relevance_floor as the gate it failed",
)
check(
    "ahead of control: clears test.material_gap, test.statistical_gate AND "
    "money.relevance_floor" not in out,
    "hook C must not be reported as clearing all three gates",
)
check("needs_data: under test.volume_floor" in out, "hook D was not held back for volume")
check(
    "test.assignment_rule" in out and "capped at `medium` confidence" in out,
    "the standing assignment-rule line is missing from the readout",
)

# The multiple-comparisons line must be printed, and must carry the rate.
check(
    "multiple comparisons: 2 non-control variant(s) read against one control"
    in out,
    "the readout does not state how many comparisons it made",
)
check(
    f"1 - 0.95^2 = {FWER_2 * 100:.1f}%" in out,
    f"the readout does not print the family-wise false positive rate "
    f"{FWER_2 * 100:.1f}% for two comparisons",
)
check(
    "correction applied: Sidak" in out,
    "the readout does not name which correction it applied",
)
check(
    f"critical value z={Z_SIDAK_2:.4f}" in out,
    f"the readout does not print the corrected critical value "
    f"{Z_SIDAK_2:.4f} recomputed here by bisection on math.erf",
)

# The money table must be printed with the figures recomputed above.
check(
    "cost per acquisition (money.relevance_floor" in out,
    "the readout printed no cost per acquisition table",
)
printed_cpa = re.search(
    r"hook C time led\s+([\d,]+\.\d\d)\s+([\d,]+)\s+([\d,]+\.\d\d)\s+\+([\d.]+)%\s+COSTS MORE",
    out,
)
check(printed_cpa is not None, "could not parse hook C's cost per acquisition row")
if printed_cpa:
    check(
        abs(float(printed_cpa.group(3).replace(",", "")) - cpa(variants["hook C time led"]))
        < 0.005,
        "script cost per acquisition disagrees with spend divided by conversions",
    )
    check(
        abs(float(printed_cpa.group(4)) / 100 - c_cpa_delta) < 0.005,
        f"script CPA delta {printed_cpa.group(4)}% disagrees with recomputed "
        f"{c_cpa_delta * 100:.1f}%",
    )

check(
    "NO BUDGET MOVE: no variant clears all three gates" in out,
    "with the only rate winner failing on money, the readout must refuse the "
    "budget move rather than staying silent about it",
)
check(
    "BUDGET MOVE SUPPORTED" not in out,
    "a budget move was recommended on a run where no variant cleared all three "
    "gates",
)

printed_gap = re.search(
    r"hook C time led\s+[\d,]+\s+0\.\d{4}\s+\+([\d.]+)%\s+([\d.]+)%", out
)
check(printed_gap is not None, "could not parse hook C gap and minimum detectable from script output")
if printed_gap:
    check(
        abs(float(printed_gap.group(1)) / 100 - c_gap) < 0.005,
        f"script gap {printed_gap.group(1)}% disagrees with recomputed {c_gap * 100:.1f}%",
    )
    recomputed_mdd = mdd_relative(variants["hook C time led"], control, Z_SIDAK_2)
    check(
        abs(float(printed_gap.group(2)) / 100 - recomputed_mdd) < 0.005,
        f"script minimum detectable {printed_gap.group(2)}% disagrees with "
        f"recomputed {recomputed_mdd * 100:.1f}%",
    )
    uncorrected_mdd = mdd_relative(variants["hook C time led"], control, Z_95)
    check(
        recomputed_mdd > uncorrected_mdd,
        "the printed minimum detectable difference must be computed on the "
        "CORRECTED critical value; if it matches the uncorrected one the "
        "correction is cosmetic",
    )
    check(
        abs(float(printed_gap.group(2)) / 100 - uncorrected_mdd) > 0.005,
        f"the script printed a minimum detectable difference equal to the "
        f"uncorrected {uncorrected_mdd * 100:.1f}%, so the Sidak correction is "
        f"printed but not applied",
    )
    check(
        float(printed_gap.group(1)) > float(printed_gap.group(2)),
        "hook C's gap must sit above its own minimum detectable difference, or "
        "the row should not be readable",
    )

# --- 3c. All three gates cleared, and the budget step that follows -----------
#
# The mirror of hook C. Without a case that PASSES the money gate, the gate is
# only ever observed refusing, and a gate that has never been seen to pass is
# indistinguishable from one that is wired shut.

money = {r["variant"]: r for r in read(TEST_MONEY)}
money_control = money["control"]
money_winner = money["hook H outcome led"]
money_gap = (cvr(money_winner) - cvr(money_control)) / cvr(money_control)
money_z = pooled_z(money_winner, money_control)
money_delta = (cpa(money_winner) - cpa(money_control)) / cpa(money_control)
check(abs(money_gap) >= 0.20, f"money-winner gap is {money_gap:.3f}, must clear the material gap")
check(abs(money_z) >= Z_95, f"money-winner z is {money_z:.3f}, must clear the statistical gate")
check(
    money_delta <= -0.10,
    f"money-winner cost per acquisition moved {money_delta * 100:+.1f}%, and it "
    f"must be at least 10% CHEAPER for this case to clear money.relevance_floor",
)
check(
    float(money_winner["conversions"]) >= 50 and float(money_control["conversions"]) >= 50,
    "both money-winner arms must clear test.volume_floor",
)

code, out = run(["scripts/test_readout.py", str(TEST_MONEY), "--ad-set-budget", "5000"])
check(code == 0, f"test_readout.py exited {code} on the money-winner case")
check(
    "ahead of control: clears test.material_gap, test.statistical_gate AND "
    "money.relevance_floor" in out,
    "a variant clearing all three gates must say so, naming all three",
)
check(
    "BUDGET MOVE SUPPORTED: hook H outcome led at -20.0% cheaper per acquisition."
    in out,
    "the supported budget move was not printed with its cost per acquisition "
    "improvement",
)
check(
    "move no more than 20% of the current ad set budget, which on the 5,000.00 "
    "supplied is 1,000.00" in out,
    "money.budget_step_cap was not sized against the supplied ad set budget",
)
check(
    "one step per 14 days (test.min_runtime)" in out,
    "the budget step must carry its minimum interval, or it becomes a weekly "
    "move and the next readout is unreadable",
)
check(
    "This pack never moves a budget" in out,
    "the budget recommendation must state that nothing here executes it",
)
check(
    "correction applied: none" in out,
    "a single comparison must say no correction was applied rather than "
    "silently using the uncorrected value",
)

# --- 3d. No spend column: a refusal, not a bare winner ----------------------
#
# The same two arms with the spend column removed. The rate gates must still
# pass and the readout must still refuse the budget move, in those words.

no_spend = {r["variant"]: r for r in read(TEST_NO_SPEND)}
check(
    "spend" not in read(TEST_NO_SPEND)[0],
    "sample-test-no-spend.csv must NOT carry a spend column; it exists to "
    "exercise the missing-money path",
)
check(
    cvr(no_spend["hook H outcome led"]) == cvr(money_winner),
    "the no-spend sample must be the money-winner sample minus its spend "
    "column, or the two runs are not comparable and the refusal proves nothing",
)

code, out = run(["scripts/test_readout.py", str(TEST_NO_SPEND)])
check(code == 0, f"test_readout.py exited {code} on the no-spend case")
check(
    "cost per acquisition: NOT SUPPLIED" in out,
    "a missing spend column must be announced, not passed over in silence",
)
check(
    "money.relevance_floor NOT COMPUTABLE" in out,
    "the verdict on a variant clearing both rate gates must name the money gate "
    "as uncomputed rather than reading as a clean win",
)
check(
    "NO BUDGET MOVE: cost per acquisition was not supplied" in out,
    "without spend the readout must say which decision it cannot make",
)
check(
    "this readout therefore" in out.lower() and "cannot recommend a budget move" in out,
    "the refusal must name the consequence, not merely the missing column",
)
check(
    "ahead of control: clears" not in out,
    "with no cost per acquisition the readout must not report a variant as "
    "ahead of control outright",
)
check(
    "BUDGET MOVE SUPPORTED" not in out,
    "a budget move was recommended with no spend data at all",
)


# --- 3e. A blank spend cell is not a zero -----------------------------------
#
# Found by mutation: removing the blank-cell guard in test_readout.py left the
# suite green, because nothing exercised a file with a spend column and an
# empty cell in it. A blank read as 0.00 produces a cost per acquisition of
# 0.00, which clears money.relevance_floor by the largest margin the table can
# show, so the silent version of this bug recommends a budget move on missing
# data.

with tempfile.TemporaryDirectory(prefix="ad-creative-selftest-") as _tmp:
    blank = Path(_tmp) / "blank-spend.csv"
    blank.write_text(
        "variant,impressions,link_clicks,conversions,spend\n"
        "control,400000,5000,65,6500.00\n"
        "hook H outcome led,400000,5000,95,\n",
        encoding="utf-8",
    )
    code, out = run(["scripts/test_readout.py", str(blank)])
    check(code != 0, f"a blank spend cell was accepted, exit {code}")
    check(
        "a blank is not a zero" in out,
        "a blank spend cell must be refused in words that say why, not "
        "defaulted to zero",
    )
    check(
        "BUDGET MOVE SUPPORTED" not in out,
        "a budget move was recommended off a blank spend cell",
    )

# Platform event totals may exceed clicks. They are not invalid exports, but
# they cannot drive the helper's binomial CVR inference; CTR remains readable.
with tempfile.TemporaryDirectory(prefix="ad-creative-selftest-") as _tmp:
    event_counts = Path(_tmp) / "event-counts.csv"
    event_counts.write_text(
        "variant,impressions,link_clicks,conversions,spend\n"
        "control,1000,100,120,100\n"
        "variant,1000,120,80,100\n",
        encoding="utf-8",
    )
    code, out = run(["scripts/test_readout.py", str(event_counts)])
    check(code == 2, f"non-binary CVR input exited {code}, expected 2")
    check(
        "unique binary-success model" in out,
        "non-binary CVR input did not name the incompatible inference model",
    )
    code, out = run(["scripts/test_readout.py", str(event_counts), "--metric", "ctr"])
    check(code == 0, f"valid CTR input was rejected because event counts exceed clicks ({code})")


# --- 4. Material gap without significance: the false ship ---------------------

small = {r["variant"]: r for r in read(TEST_SMALL)}
small_control = small["control"]
small_variant = small["hook E urgency led"]
small_gap = (cvr(small_variant) - cvr(small_control)) / cvr(small_control)
small_z = pooled_z(small_variant, small_control)
small_mdd = mdd_relative(small_variant, small_control)
check(abs(small_gap) >= 0.20, f"small-sample gap is {small_gap:.3f}, it must clear the material gap")
check(abs(small_z) < Z_95, f"small-sample z is {small_z:.3f}, it must fail the statistical gate")
check(small_mdd > abs(small_gap), "the minimum detectable difference must exceed the observed gap here")
check(
    float(small_control["conversions"]) >= 50 and float(small_variant["conversions"]) >= 50,
    "both small-sample arms must clear test.volume_floor, or the volume floor "
    "and not the statistical gate is what stops the verdict",
)

code, out = run(["scripts/test_readout.py", str(TEST_SMALL)])
check(code == 0, f"test_readout.py exited {code} on the small-sample case")
check(
    "tie: fails test.statistical_gate only" in out,
    "a 24% gap on 50 conversions per arm must be called a tie, and the reason "
    "must name the statistical gate rather than the material gap",
)
check("run it longer" in out, "the statistical-gate failure must state its next action")
check(
    "ahead of control" not in out,
    "the small-sample case must not be reported as ahead of control",
)
small_printed = re.search(r"hook E urgency led\s+[\d,]+\s+0\.\d{4}\s+\+([\d.]+)%\s+([\d.]+)%", out)
check(small_printed is not None, "could not parse the small-sample row")
if small_printed:
    check(
        abs(float(small_printed.group(2)) / 100 - small_mdd) < 0.005,
        "script minimum detectable disagrees with recomputed value on the small sample",
    )
    check(
        float(small_printed.group(2)) > float(small_printed.group(1)),
        "the printed minimum detectable must exceed the printed gap here, which "
        "is the whole reason the verdict is a tie",
    )

# --- 5. Significance without material gap: the discarded real difference -----

large = {r["variant"]: r for r in read(TEST_LARGE)}
large_control = large["control"]
large_variant = large["hook F proof led"]
large_gap = (cvr(large_variant) - cvr(large_control)) / cvr(large_control)
large_z = pooled_z(large_variant, large_control)
large_mdd = mdd_relative(large_variant, large_control)
check(abs(large_gap) < 0.20, f"large-sample gap is {large_gap:.3f}, it must fail the material gap")
check(abs(large_z) >= Z_95, f"large-sample z is {large_z:.3f}, it must clear the statistical gate")
check(large_mdd < abs(large_gap), "the minimum detectable difference must sit below the observed gap here")

code, out = run(["scripts/test_readout.py", str(TEST_LARGE)])
check(code == 0, f"test_readout.py exited {code} on the large-sample case")
check(
    "tie: fails test.material_gap only" in out,
    "a real 6% difference on 5,000 conversions per arm must name the material "
    "gap as the gate it failed, not the statistical one",
)
check(
    "the difference is real and too small to act on" in out,
    "the material-gap failure must state that the difference is real",
)
check(
    "fails test.statistical_gate" not in out,
    "the large-sample case must not be blamed on the statistical gate",
)

# --- 6. Impression share skew voids the comparison before any gap ------------

skew = {r["variant"]: r for r in read(TEST_SKEW)}
skew_total = sum(float(r["impressions"]) for r in skew.values())
skew_share = float(skew["hook G founder story"]["impressions"]) / skew_total
skew_gap = (cvr(skew["hook G founder story"]) - cvr(skew["control"])) / cvr(skew["control"])
check(skew_share < 0.15, f"skew sample share is {skew_share:.3f}, it must sit under the floor")
check(
    abs(skew_gap) >= 0.20 and float(skew["hook G founder story"]["conversions"]) >= 50,
    "the skewed variant must look like a large, well-powered winner, or the "
    "void is not doing any work",
)

code, out = run(["scripts/test_readout.py", str(TEST_SKEW)])
check(code == 2, f"skewed delivery exited {code}, expected 2")
check("VOID" in out, "skewed delivery did not void the comparison")
check(
    "vs control" not in out and "min detectable" not in out,
    "the gap table was printed despite the comparison being void",
)
check(
    "ahead of control" not in out and "tie:" not in out,
    "a verdict was reported on a voided comparison",
)
if "VOID" in out and "BELOW FLOOR" in out:
    check(
        out.index("BELOW FLOOR") < out.index("VOID"),
        "the void must be reported alongside the delivery shares that caused it",
    )
check(
    f"{skew_share * 100:.1f}%" in out,
    "the void must print the offending variant's actual impression share",
)

# --- 7. The worked example must quote the numbers the scripts actually print -

worked = WORKED.read_text(encoding="utf-8")
# A figure present SOMEWHERE in the file is not the same as a figure attached
# to the right claim. An auditor swapped the small-sample narrative so the
# minimum detectable difference was described as the lift and the lift as the
# minimum detectable difference, reversing the entire lesson of that run, and a
# flat "is this number in the file" list stayed green because both numbers were
# still present. So each figure is now checked INSIDE the prose sentence that
# makes the claim it belongs to.
#
# The check runs on prose only. Fenced transcript blocks are stripped first,
# because those are already covered line by line, exactly, further down.

def prose_sentences(text: str) -> list[str]:
    out, in_block = [], False
    kept = []
    for raw in text.splitlines():
        if raw.startswith("```"):
            in_block = not in_block
            continue
        if not in_block:
            kept.append(raw)
    # Markdown emphasis is stripped BEFORE splitting. A sentence ending in
    # "still a tie.**" does not end in a full stop until the asterisks go, and
    # leaving them on silently glues two claims into one, which is precisely
    # the failure this gate exists to catch.
    flat = " ".join(" ".join(kept).replace("*", "").replace("`", "").split())
    # Split on sentence enders only. A colon does NOT end a sentence here: the
    # worked example routinely writes "it moves a long way: 1.35 against 2.40",
    # and splitting there would strand the figures away from their claim.
    for sentence in re.split(r"(?<=[.;])\s+", flat):
        if sentence.strip():
            out.append(sentence.strip())
    return out


SENTENCES = prose_sentences(worked)


def sentences_with(*words: str) -> list[str]:
    return [s for s in SENTENCES if all(w in s for w in words)]


# (figure, words the sentence carrying it must contain, what breaks if it moves)
FIGURE_IN_CONTEXT = [
    ("-27.5%", ("CTR",), "the link CTR fall must be quoted where CTR is discussed"),
    ("23.6%", ("CPM",), "the CPM rise must be quoted where CPM is discussed"),
    ("30.8%", ("spend",), "the spend change must be quoted where spend is discussed"),
    ("9.1%", ("Frequency rose",), "the frequency rise must be quoted as a frequency rise"),
    ("2.40", ("frequency",), "the corrected frequency must sit with frequency"),
    ("1.35", ("frequency",), "the understated frequency must sit with frequency"),
    ("36.8%", ("New reach fell",), "the new-reach fall must be quoted as a new-reach fall"),
    ("44.0%", ("spend held",), "the saturation sample's fall belongs with its spend hold"),
    ("47.3%", ("ahead of control",), "hook C's lift must be described as a lift"),
    ("43.2%", ("minimum detectable difference",), "hook C's corrected minimum detectable difference must be named as one"),
    ("112.00", ("acquire",), "hook C's cost per acquisition must sit with the acquisition claim"),
    ("12.0%", ("worse",), "hook C's cost penalty must be described as worse, not better"),
    ("9.8%", ("noise alone",), "the family-wise rate must be described as the chance of a winner on noise"),
    ("2.2365", ("critical value",), "the corrected critical value must be named as one"),
    ("1.9600", ("critical value",), "the uncorrected critical value must be named as one"),
    ("20.0%", ("cheaper",), "the money winner's improvement must be described as cheaper"),
    ("80.00", ("acquired customers",), "the money winner's cost per acquisition must sit with the acquisition claim"),
    ("37.8%", ("minimum detectable difference",), "the uncorrected minimum detectable difference must be named as one"),
    ("1,000.00", ("budget",), "the budget step must be quoted where the budget is discussed"),
    ("24.0% lift", ("test.material_gap",), "the small sample's lift must be named as a lift, against the material gap"),
    ("40.3%", ("minimum detectable difference",), "the small sample's minimum detectable difference must be named as one"),
    ("10.0%", ("impressions",), "the skewed variant's share must sit with impressions"),
]
for figure, words, why in FIGURE_IN_CONTEXT:
    hits = [s for s in sentences_with(*words) if figure in s]
    check(
        bool(hits),
        f"worked example: {figure} does not appear in any prose sentence "
        f"containing {' and '.join(repr(w) for w in words)}. {why}. Either the "
        f"figure has drifted from the scripts or it has been moved onto the "
        f"wrong claim, and the second is the one a flat presence check misses.",
    )

# The specific reversal that got past the old gate: the lift and the minimum
# detectable difference swapping places in run 4. Assert the ORDER of the claim.
small_lift = sentences_with("24.0% lift", "test.material_gap")
small_mdd = sentences_with("40.3%", "minimum detectable difference")
check(
    bool(small_lift) and bool(small_mdd),
    "run 4 must state 24.0% as the lift and 40.3% as the minimum detectable "
    "difference, in those roles; swapping them reverses the lesson of the run "
    "while leaving both numbers in the file",
)
check(
    not sentences_with("40.3% lift"),
    "run 4 describes 40.3% as the lift; that is the minimum detectable "
    "difference and the two have been swapped",
)
check(
    all("24.0%" not in s for s in sentences_with("minimum detectable difference")),
    "run 4 describes 24.0% as the minimum detectable difference; that is the "
    "observed lift and the two have been swapped",
)

check(chr(8212) not in worked, "worked example contains an em dash")
check("hypothesis" in worked, "the fatigue reading must be labelled a hypothesis")
check(
    "`low`" in worked,
    "the fatigue row's confidence label must be `low` while spend moves inside "
    "the window",
)
check(
    "money.relevance_floor" in worked and "money.budget_step_cap" in worked,
    "the worked example must show the money gate and the budget step, or the "
    "pack teaches a winner call with no money in it",
)
check(
    "BLOCKED BY SPEND HOLD" in worked and "different state from the flag "
    "reading clear" in worked,
    "the worked example must show the spend-hold block and say it is not the "
    "flag reading clear",
)
check(
    "Sidak" in worked and "family-wise" in worked,
    "the worked example must state the multiple-comparisons correction it ran "
    "under and name the family-wise rate",
)
check(
    "lifetime-to-date" in worked,
    "the worked example must show how new reach is actually pulled, not point "
    "at a report nobody can name",
)



# --- 5. Every quoted transcript line must be a line the scripts really print --
#
# The earlier version of this check asserted that a handful of figures appeared
# SOMEWHERE in the worked example. An auditor moved two of them onto the wrong
# sentence and it stayed green, and a stale signal line ("clear (1.35 against
# 3.0)") survived a rewrite inside a block whose own frequency row said 2.40.
# So the gate now takes every line inside a fenced block that looks like script
# output and asserts that exact line exists in a real run.

TRANSCRIPT_PREFIXES = (
    "fatigue.", "test.", "link CTR", "CPM", "frequency", "impressions",
    "link clicks", "spend", "metric", "variant", "control", "hook ",
    "INCONCLUSIVE", "BLOCKED", "VOID",
    # Added with the money gate and the multiple-comparisons block, so their
    # lines are covered by the same exact-line gate as the tables were.
    "new reach", "cost per acquisition", "delivery share",
    "multiple comparisons", "family-wise", "correction applied",
    "NO BUDGET MOVE", "BUDGET MOVE SUPPORTED", "Recommended step",
)

REAL_RUNS = [
    ["scripts/fatigue_curve.py", str(DAILY)],
    ["scripts/fatigue_curve.py", str(DAILY), "--window-reach", "123727,127540"],
    ["scripts/fatigue_curve.py", str(DAILY_LOW)],
    ["scripts/test_readout.py", str(TEST)],
    ["scripts/test_readout.py", str(TEST_SMALL)],
    ["scripts/test_readout.py", str(TEST_LARGE)],
    ["scripts/test_readout.py", str(TEST_SKEW)],
    ["scripts/test_readout.py", str(TEST_MONEY), "--ad-set-budget", "5000"],
    ["scripts/test_readout.py", str(TEST_NO_SPEND)],
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--new-reach", "21500,38400"],
    [
        "scripts/fatigue_curve.py",
        str(DAILY_SAT),
        "--lifetime-reach",
        "130400,108900,70500",
    ],
    ["scripts/fatigue_curve.py", str(DAILY_SAT), "--lifetime-reach", "130400,108900"],
    [
        "scripts/fatigue_curve.py",
        str(DAILY),
        "--window-reach",
        "123727,127540",
        "--lifetime-reach",
        "275000,215000,120000",
    ],
    [
        "scripts/fatigue_curve.py",
        str(DAILY),
        "--window-reach",
        "123727,127540",
        "--new-reach",
        "60000,95000",
    ],
]

# Two forms of the real output. The exact-line set catches a doctored table row.
# The whitespace-normalised blob catches a quoted line that the document wrapped
# across two lines, which is not drift and must not fail.
# The worked example also quotes the truncated-input refusal, which has no
# checked-in file on purpose: a 15-row CSV is not sample data, it is a demo of a
# gap. Recreate it here so its transcript is covered like every other one.
_short_dir = tempfile.TemporaryDirectory(prefix="ad-creative-selftest-")
_short = Path(_short_dir.name) / "transcript-short.csv"
_short.write_text(
    "".join(DAILY.read_text(encoding="utf-8").splitlines(keepends=True)[:16]),
    encoding="utf-8",
)
REAL_RUNS.append(["scripts/fatigue_curve.py", str(_short)])

real_lines: set[str] = set()
real_blob_parts: list[str] = []
for argv in REAL_RUNS:
    _, out = run(argv)
    for line in out.splitlines():
        stripped = line.strip()
        if stripped:
            real_lines.add(stripped)
    real_blob_parts.append(" ".join(out.split()))
real_blob = "  ".join(real_blob_parts)

worked_text = WORKED.read_text(encoding="utf-8")
in_block = False
quoted = 0
for raw in worked_text.splitlines():
    if raw.startswith("```"):
        in_block = not in_block
        continue
    if not in_block:
        continue
    stripped = raw.strip()
    if not stripped.startswith(TRANSCRIPT_PREFIXES):
        continue
    quoted += 1
    check(
        stripped in real_lines or " ".join(stripped.split()) in real_blob,
        f"worked example quotes a line no script prints: {stripped!r}",
    )

# A totals row, a repeated variant and a nonsense metric, on input small enough
# to count by hand: 100 of 2,000 against 150 of 2,000 is +50%, one comparison.
_two = (
    "variant,impressions,link_clicks,conversions,spend\n"
    "control,100000,2000,100,2000\nB,100000,2000,150,2000\n"
)
with tempfile.TemporaryDirectory() as _tmp:
    _csv = Path(_tmp) / "t.csv"
    _csv.write_text(_two + "Total,200000,4000,250,4000\n", encoding="utf-8")
    code, out = run(["scripts/test_readout.py", str(_csv)])
    check(code == 0 and "+50.0%" in out and "1 non-control variant(s)" in out,
          f"totals row counted as a variant: {out}")
    _csv.write_text(_two + "B,100000,2000,150,2000\n", encoding="utf-8")
    code, out = run(["scripts/test_readout.py", str(_csv)])
    check(code != 0 and "more than one row" in out, f"repeated variant accepted: {out}")
    for _bad in ("nan", "-200"):
        _csv.write_text(
            f"date,impressions,reach,link_clicks,spend\n2026-06-01,10000,5000,{_bad},100\n",
            encoding="utf-8",
        )
        code, out = run(["scripts/fatigue_curve.py", str(_csv)])
        check(code != 0 and "finite non-negative" in out, f"link_clicks={_bad} accepted: {out}")
    # 45.123 is 45123 in a European export, and must not be read as 45.
    for _script, _text in (
        ("test_readout.py",
         "variant,impressions,link_clicks,conversions\nA,45.123,1.234,90\nB,46.123,1.534,130\n"),
        ("fatigue_curve.py",
         "date,impressions,reach,link_clicks,spend\n2026-06-01,45.123,30.123,1.234,850\n"),
    ):
        _csv.write_text(_text, encoding="utf-8")
        code, out = run([f"scripts/{_script}", str(_csv)])
        check(code != 0 and "thousands separator" in out, f"{_script} read 45.123 as 45: {out}")

_short_dir.cleanup()

check(quoted >= 20, f"only {quoted} transcript lines checked; the gate is not covering the file")

if failures:
    print("\n".join(f"FAIL: {f}" for f in failures))
    print(f"\n{len(failures)} failure(s)")
    sys.exit(1)
print("OK: scripts, thresholds, sample data and worked example agree")
