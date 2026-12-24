#!/usr/bin/env python3
"""Windowed fatigue arithmetic for one creative.

Implements the signals that `creative-fatigue-read-ad-creative` reads, and
nothing else. The verdict stays in the skill; this script only produces the
numbers the verdict is applied to, because a model eyeballing a period-over-
period rate change on twenty-eight rows of daily data gets it wrong quietly.

Every threshold below is READ AT RUN TIME from `references/ad-creative-thresholds.md`
rather than restated here, so that a value changed in that file changes the
behaviour of this script. A missing or unparseable key stops the run with a
message naming the key; there is no silent fallback default, because a silent
fallback is how a script comes to disagree with its own documentation.
The list below names KEYS and not values for the same reason: a number typed
here is a second copy that drifts. Every run prints the values it resolved, on
the `resolved:` line at the top of its output.

  fatigue.window               comparison window, in days
  fatigue.volume_floor         impressions required in EACH window
  fatigue.ctr_decline_flag     link CTR fall, the primary signal
  fatigue.frequency_rise_flag  windowed frequency rise, second signal
  fatigue.saturation_flag      new reach fall while spend holds, second signal
  fatigue.frequency_ceiling    absolute windowed frequency, second signal
  fatigue.cpm_rise_flag        CPM rise, reported alongside the CTR fall
  fatigue.refresh_floor        days since the last creative edit

Three things this deliberately does NOT do. It does not apply
`fatigue.verdict_rule`, because that is a judgement about which signals fired
together and it belongs in the skill's decision rules where a human can read
it. It does not compute lifetime frequency, because lifetime frequency only
ever rises and would report fatigue on any ad old enough. And it does not
invent new reach: where the input cannot give it, `fatigue.saturation_flag`
is printed as not computable rather than left out, because a signal missing
from a list reads as a signal that did not fire.

Input: a CSV with a header row and these columns, one row per day, one
creative only:

    date,impressions,reach,link_clicks,spend

`reach` is reach for that day. Daily reach summed across a window overstates
window reach, because the same person can be reached on two days. That
overstatement makes frequency look LOWER than it is, so the script reports the
frequency it can compute and labels it, rather than pretending to a number the
export does not carry. If your export gives window-level reach, pass it with
--window-reach and the script uses it instead.

New reach is the people reached in a window who had NOT been reached by this
creative before that window. No daily export carries it, and there is no report
called "new reach" to go and find. HOW TO PULL IT, in the interface, without
naming a report that does not exist:

  Set the date range to the creative's first day through the END of a window,
  with reach as a column, and read the reach figure. That is the creative's
  LIFETIME-TO-DATE reach at that moment, because reach is deduplicated across
  whatever range you ask for. Do it three times, at three cut-off dates:

    L2  first day through the end of the CURRENT window
    L1  first day through the end of the PRIOR window
    L0  first day through the day BEFORE the prior window started

  Then new reach in the current window is L2 - L1, and in the prior window it
  is L1 - L0. Pass those three cut-off readings to `--lifetime-reach` in that
  order and the script does the subtraction. Two readings are accepted and give
  the current window only, which is not enough for the signal, and the script
  says exactly which third number is missing rather than proceeding.

`--new-reach` still takes the two subtracted figures directly, for an export
that already carries them. Without one of the two flags,
`fatigue.saturation_flag` cannot be computed at all.

Usage:
    python3 scripts/fatigue_curve.py examples/sample-creative-daily.csv
    python3 scripts/fatigue_curve.py data.csv --window 14
    python3 scripts/fatigue_curve.py data.csv --window-reach 41000,38200
    python3 scripts/fatigue_curve.py data.csv --lifetime-reach 214000,192500,153600
    python3 scripts/fatigue_curve.py data.csv --new-reach 22400,38900
    python3 scripts/fatigue_curve.py data.csv --last-edit 2026-08-12
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

REQUIRED = ["date", "impressions", "reach", "link_clicks", "spend"]

THRESHOLDS_FILE = Path(__file__).resolve().parents[1] / "references" / "ad-creative-thresholds.md"


# --- thresholds are read from the file, never restated here ------------------

def load_threshold_cells(path: Path = THRESHOLDS_FILE) -> dict[str, str]:
    """Map every `group.key` in the thresholds tables to its Value cell."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(
            f"cannot read thresholds file at {path}: {exc}. This script has no "
            f"built-in defaults and will not guess."
        ) from exc
    cells: dict[str, str] = {}
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        parts = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(parts) < 2:
            continue
        match = re.fullmatch(r"`([a-z_]+\.[a-z_]+)`", parts[0])
        if match:
            cells[match.group(1)] = parts[1]
    return cells


def threshold_number(cells: dict[str, str], key: str, index: int = 0) -> float:
    """The index-th number in that key's Value cell. Loud on any failure."""
    if key not in cells:
        raise SystemExit(
            f"threshold {key} is not in {THRESHOLDS_FILE}. Add it there first; "
            f"this script will not substitute a default."
        )
    numbers = re.findall(r"\d[\d,]*(?:\.\d+)?", cells[key])
    if len(numbers) <= index:
        raise SystemExit(
            f"threshold {key} has no number at position {index + 1} in its "
            f"value cell: {cells[key]!r}"
        )
    return float(numbers[index].replace(",", ""))


def parse_rows(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit(f"missing column(s): {', '.join(missing)}")
        rows = []
        for line_no, raw in enumerate(reader, start=2):
            label = (raw["date"] or "").strip().casefold()
            if label in {"total", "totals", "grand total"} or label.startswith("total:"):
                print(f"NOTE: totals row left out: row {line_no}", file=sys.stderr)
                continue
            try:
                for key in ("impressions", "reach", "link_clicks"):
                    # "45.123" is 45123 in a European export and 45.123 to float().
                    if re.fullmatch(r"\d{1,3}(\.\d{3})+", (raw[key] or "").strip()):
                        raise ValueError(
                            f"{key} {raw[key].strip()} looks like a thousands "
                            "separator; export without separators"
                        )
                row = {
                    "date": parse_date(raw["date"]),
                    "impressions": float(raw["impressions"]),
                    "reach": float(raw["reach"]),
                    "link_clicks": float(raw["link_clicks"]),
                    "spend": float(raw["spend"]),
                }
                for key in ("impressions", "reach", "link_clicks", "spend"):
                    if not math.isfinite(row[key]) or row[key] < 0:
                        raise ValueError(f"{key} must be a finite non-negative number")
                rows.append(row)
            except (ValueError, TypeError) as exc:
                raise SystemExit(f"row {line_no}: {exc}") from exc
    if not rows:
        raise SystemExit("no data rows")
    rows.sort(key=lambda r: r["date"])
    duplicates = [row["date"] for index, row in enumerate(rows[1:], start=1)
                  if row["date"] == rows[index - 1]["date"]]
    if duplicates:
        raise SystemExit(
            "duplicate daily date(s): " + ", ".join(str(day) for day in duplicates)
        )
    return rows


def parse_date(value: str) -> date:
    value = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unreadable date: {value!r}")


def totals(rows: list[dict]) -> dict:
    return {
        "days": len(rows),
        "impressions": sum(r["impressions"] for r in rows),
        "reach_sum": sum(r["reach"] for r in rows),
        "link_clicks": sum(r["link_clicks"] for r in rows),
        "spend": sum(r["spend"] for r in rows),
    }


def rates(block: dict, window_reach: float | None) -> dict:
    impressions = block["impressions"]
    ctr = block["link_clicks"] / impressions if impressions else None
    cpm = (block["spend"] / impressions * 1000) if impressions else None
    reach = window_reach if window_reach else block["reach_sum"]
    frequency = impressions / reach if reach else None
    return {"ctr": ctr, "cpm": cpm, "frequency": frequency, "reach_used": reach}


def relative_change(current: float | None, prior: float | None) -> float | None:
    if current is None or prior in (None, 0):
        return None
    return (current - prior) / prior


def fmt_pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def fmt_rate(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def pair(text: str, label: str) -> tuple[float, float]:
    try:
        a, b = (float(x) for x in text.split(","))
    except ValueError:
        raise SystemExit(f"{label} expects two numbers: current,prior")
    return a, b


def new_reach_from_lifetime(text: str) -> tuple[float | None, float | None, str]:
    """Turn lifetime-to-date reach cut-offs into new reach per window.

    Takes L2,L1[,L0]: the creative's lifetime-to-date reach read at the end of
    the current window, at the end of the prior window, and at the day before
    the prior window began. Returns (new reach current, new reach prior, note).

    With only two readings the prior window's new reach cannot be derived, and
    the function says which reading is missing rather than returning a number
    the caller will treat as complete.
    """
    try:
        values = [float(x.strip()) for x in text.split(",")]
    except ValueError:
        raise SystemExit(
            "--lifetime-reach expects numbers: L2,L1[,L0], where L2 is "
            "lifetime-to-date reach at the end of the current window, L1 at "
            "the end of the prior window, and L0 at the day before the prior "
            "window began."
        )
    if len(values) not in (2, 3):
        raise SystemExit(
            f"--lifetime-reach takes two or three readings, got {len(values)}. "
            f"Three gives new reach for both windows; two gives the current "
            f"window only."
        )
    for earlier, later, names in zip(values[1:], values[:-1], [("L1", "L2"), ("L0", "L1")]):
        if later < earlier:
            raise SystemExit(
                f"--lifetime-reach: {names[1]}={later:,.0f} is below "
                f"{names[0]}={earlier:,.0f}. Lifetime-to-date reach cannot "
                f"fall, so these are not lifetime readings, or they are in the "
                f"wrong order. The order is most recent first."
            )
    current = values[0] - values[1]
    if len(values) == 2:
        return (
            current,
            None,
            f"new reach current = {values[0]:,.0f} - {values[1]:,.0f} = "
            f"{current:,.0f}. The prior window's new reach needs a third "
            f"reading, lifetime-to-date reach at the day before the prior "
            f"window began, and without it there is nothing to compare the "
            f"current figure against.",
        )
    prior = values[1] - values[2]
    return (
        current,
        prior,
        f"new reach from lifetime-to-date readings: current = "
        f"{values[0]:,.0f} - {values[1]:,.0f} = {current:,.0f}, prior = "
        f"{values[1]:,.0f} - {values[2]:,.0f} = {prior:,.0f}.",
    )


def main() -> int:
    cells = load_threshold_cells()
    window_default = int(threshold_number(cells, "fatigue.window"))
    volume_floor = threshold_number(cells, "fatigue.volume_floor")
    ctr_decline_flag = threshold_number(cells, "fatigue.ctr_decline_flag") / 100
    frequency_ceiling = threshold_number(cells, "fatigue.frequency_ceiling")
    cpm_rise_flag = threshold_number(cells, "fatigue.cpm_rise_flag") / 100
    frequency_rise_flag = threshold_number(cells, "fatigue.frequency_rise_flag") / 100
    saturation_flag = threshold_number(cells, "fatigue.saturation_flag", 0) / 100
    saturation_spend_band = threshold_number(cells, "fatigue.saturation_flag", 1) / 100
    refresh_floor_days = int(threshold_number(cells, "fatigue.refresh_floor"))

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path")
    parser.add_argument("--window", type=int, default=window_default)
    parser.add_argument(
        "--window-reach",
        help="window-level reach as current,prior. Use when the export gives "
        "deduplicated reach per window rather than per day.",
    )
    parser.add_argument(
        "--new-reach",
        help="people reached in each window who had not been reached by this "
        "creative before it, as current,prior. Required for "
        "fatigue.saturation_flag; no daily export carries it. Use "
        "--lifetime-reach instead if you are pulling it yourself.",
    )
    parser.add_argument(
        "--lifetime-reach",
        help="the creative's lifetime-to-date reach read at three cut-off "
        "dates, most recent first: end of the current window, end of the prior "
        "window, day before the prior window began. The script subtracts them "
        "into new reach per window. Two readings are accepted and cover the "
        "current window only.",
    )
    parser.add_argument(
        "--last-edit",
        help="date of the last creative change on this ad (YYYY-MM-DD). "
        "Checked against fatigue.refresh_floor. Without it the floor cannot "
        "be checked and the script says so rather than assuming it passed.",
    )
    args = parser.parse_args()

    rows = parse_rows(args.csv_path)
    window = args.window
    needed = window * 2

    reach_current = reach_prior = None
    if args.window_reach:
        reach_current, reach_prior = pair(args.window_reach, "--window-reach")
    new_reach_current = new_reach_prior = None
    new_reach_note = None
    if args.new_reach and args.lifetime_reach:
        raise SystemExit(
            "pass --new-reach or --lifetime-reach, not both. Two routes to the "
            "same pair of numbers that disagree is worse than neither."
        )
    if args.new_reach:
        new_reach_current, new_reach_prior = pair(args.new_reach, "--new-reach")
        new_reach_note = (
            "new reach supplied directly with --new-reach. It was not derived "
            "from lifetime-to-date readings here, so the subtraction behind it "
            "is not visible to this script."
        )
    elif args.lifetime_reach:
        new_reach_current, new_reach_prior, new_reach_note = new_reach_from_lifetime(
            args.lifetime_reach
        )

    print(f"file: {args.csv_path}")
    print(f"thresholds: {THRESHOLDS_FILE.name}, read at run time")
    print(
        f"resolved: fatigue.window={window_default}d "
        f"fatigue.volume_floor={volume_floor:,.0f} "
        f"fatigue.ctr_decline_flag={ctr_decline_flag * 100:.0f}% "
        f"fatigue.frequency_rise_flag={frequency_rise_flag * 100:.0f}% "
        f"fatigue.saturation_flag={saturation_flag * 100:.0f}%/"
        f"{saturation_spend_band * 100:.0f}% "
        f"fatigue.frequency_ceiling={frequency_ceiling:.1f} "
        f"fatigue.cpm_rise_flag={cpm_rise_flag * 100:.0f}% "
        f"fatigue.refresh_floor={refresh_floor_days}d"
    )
    print(f"rows: {len(rows)} daily rows, {rows[0]['date']} to {rows[-1]['date']}")
    print(f"window: {window} calendar days versus the previous {window} (fatigue.window)")
    print()

    if len(rows) < needed:
        print(
            f"INCONCLUSIVE: {len(rows)} days supplied, {needed} needed for a "
            f"{window}-day comparison. No fatigue signal is computable."
        )
        print("This is a data gap, not a finding. Do not report it as a pass.")
        return 2
    required_dates = [rows[-1]["date"] - timedelta(days=offset) for offset in range(needed)]
    available_dates = {row["date"] for row in rows}
    missing_dates = sorted(set(required_dates) - available_dates)
    if missing_dates:
        print(
            "INCONCLUSIVE: the final comparison needs consecutive daily rows; "
            "missing " + ", ".join(str(day) for day in missing_dates) + ". "
            "No fatigue signal is computable."
        )
        return 2

    # --- fatigue.refresh_floor, checked against a real edit date -------------
    if args.last_edit:
        try:
            last_edit = parse_date(args.last_edit)
        except ValueError as exc:
            raise SystemExit(f"--last-edit: {exc}") from exc
        comparison_start = rows[-needed]["date"]
        if last_edit > rows[-1]["date"]:
            print(
                f"BLOCKED: --last-edit {last_edit} is after the final data date "
                f"{rows[-1]['date']}. Correct the input."
            )
            return 2
        if last_edit >= comparison_start:
            print(
                f"BLOCKED: the creative was changed on {last_edit} inside the "
                f"comparison period {comparison_start}..{rows[-1]['date']}. "
                "Both windows are contaminated; no fatigue signal is computed."
            )
            return 2
        days_since_edit = (rows[-1]["date"] - last_edit).days + 1
        if days_since_edit < refresh_floor_days:
            print(
                f"BLOCKED: the creative was last changed on {last_edit}, which "
                f"is {days_since_edit} day(s) before the end of the data, under "
                f"fatigue.refresh_floor of {refresh_floor_days} days. Delivery "
                f"has not settled and any decline here is the learning period. "
                f"No signal is computed."
            )
            return 2
        print(
            f"fatigue.refresh_floor: last creative change {last_edit}, "
            f"{days_since_edit} days of settled delivery, floor is "
            f"{refresh_floor_days}. Clear."
        )
    else:
        print(
            "fatigue.refresh_floor: NOT CHECKED. No --last-edit supplied, and "
            "the span of the rows in the file is not the same thing as days "
            "since the last creative change. If this ad was edited inside "
            "either window, every signal below is reading the learning period."
        )
    print()

    current = totals(rows[-window:])
    prior = totals(rows[-needed:-window])
    cur = rates(current, reach_current)
    pri = rates(prior, reach_prior)

    if not args.window_reach:
        print(
            "NOTE: frequency below uses summed daily reach, which overstates "
            "window reach and therefore UNDERSTATES frequency. Treat a "
            "frequency reading near the ceiling as needs_data, not as clear."
        )
        print()

    ctr_change = relative_change(cur["ctr"], pri["ctr"])
    cpm_change = relative_change(cur["cpm"], pri["cpm"])
    freq_change = relative_change(cur["frequency"], pri["frequency"])
    spend_change = relative_change(current["spend"], prior["spend"])
    new_reach_change = relative_change(new_reach_current, new_reach_prior)

    print(f"{'metric':<14}{'current':>12}{'prior':>12}{'change':>12}")
    print(f"{'impressions':<14}{current['impressions']:>12,.0f}{prior['impressions']:>12,.0f}{'':>12}")
    print(f"{'link clicks':<14}{current['link_clicks']:>12,.0f}{prior['link_clicks']:>12,.0f}{'':>12}")
    print(f"{'spend':<14}{current['spend']:>12,.2f}{prior['spend']:>12,.2f}{fmt_pct(spend_change):>12}")
    print(f"{'link CTR':<14}{fmt_rate(cur['ctr']):>12}{fmt_rate(pri['ctr']):>12}{fmt_pct(ctr_change):>12}")
    print(f"{'CPM':<14}{cur['cpm']:>12,.2f}{pri['cpm']:>12,.2f}{fmt_pct(cpm_change):>12}")
    current_frequency = "n/a" if cur["frequency"] is None else f"{cur['frequency']:.2f}"
    prior_frequency = "n/a" if pri["frequency"] is None else f"{pri['frequency']:.2f}"
    print(f"{'frequency':<14}{current_frequency:>12}{prior_frequency:>12}{fmt_pct(freq_change):>12}")
    if new_reach_current is not None:
        prior_text = "n/a" if new_reach_prior is None else f"{new_reach_prior:,.0f}"
        print(
            f"{'new reach':<14}{new_reach_current:>12,.0f}{prior_text:>12}"
            f"{fmt_pct(new_reach_change):>12}"
        )
    print()
    if new_reach_note:
        print(new_reach_note)
        print()

    # --- fatigue.volume_floor is a hard precondition on every signal ---------
    volume_ok = (
        current["impressions"] >= volume_floor and prior["impressions"] >= volume_floor
    )
    if not volume_ok:
        print(
            f"BLOCKED: fatigue.volume_floor requires {volume_floor:,.0f} "
            f"impressions in EACH window. This creative has "
            f"{current['impressions']:,.0f} current and "
            f"{prior['impressions']:,.0f} prior. NO SIGNAL MAY FIRE below the "
            f"floor, so none is evaluated: a 25% link CTR swing on this much "
            f"volume is a Tuesday, not decay."
        )
        print()
        print("signals")
        for key in (
            "fatigue.ctr_decline_flag",
            "fatigue.frequency_rise_flag",
            "fatigue.saturation_flag",
            "fatigue.frequency_ceiling",
            "fatigue.cpm_rise_flag",
        ):
            print(f"  {key:<28}not evaluated: under fatigue.volume_floor")
        print()
        print(
            "This is a volume gap, not a finding. Do not report it as a pass, "
            "and do not report the creative as healthy."
        )
        return 2

    ctr_fired = ctr_change is not None and ctr_change <= -ctr_decline_flag
    freq_rise_fired = freq_change is not None and freq_change >= frequency_rise_flag
    ceiling_fired = cur["frequency"] is not None and cur["frequency"] >= frequency_ceiling
    ceiling_prior = pri["frequency"] is not None and pri["frequency"] >= frequency_ceiling
    cpm_fired = cpm_change is not None and cpm_change >= cpm_rise_flag

    # --- fatigue.saturation_flag, and the three ways it fails to fire -------
    #
    # These are not the same state and must never print the same way. Not
    # computable means the input cannot answer the question. Blocked by the
    # spend hold means the new-reach fall IS there and cannot be told apart
    # from the budget change that happened alongside it. Clear means the
    # question was asked and answered no. Only the last is evidence.
    # `saturation_fired` is set ONCE, at the bottom. The branches above it set
    # a state string and nothing else, so there is no per-branch assignment
    # sitting there looking as though it decides something it does not.
    saturation_state = None
    saturation_blocked_by_spend = False
    saturation_fired = False
    if new_reach_current is None:
        saturation_state = (
            "not computable: no --new-reach or --lifetime-reach supplied, and "
            "new reach cannot be derived from a daily impressions/reach export"
        )
    elif new_reach_prior is None:
        saturation_state = (
            "not computable: new reach for the current window only. The signal "
            "is a CHANGE in new reach, so it needs the prior window too"
        )
    elif new_reach_change is None:
        saturation_state = (
            "not computable: prior-window new reach is zero, so a relative "
            "change has no denominator"
        )
    elif spend_change is None:
        saturation_state = "not computable: spend change unavailable"
    elif abs(spend_change) > saturation_spend_band:
        saturation_blocked_by_spend = True
        direction = "fell" if new_reach_change < 0 else "rose"
        would_have = (
            "would have fired"
            if new_reach_change <= -saturation_flag
            else "would not have fired"
        )
        saturation_state = (
            f"BLOCKED BY SPEND HOLD: new reach {direction} "
            f"{fmt_pct(abs(new_reach_change))} while spend moved "
            f"{fmt_pct(spend_change)}, outside the "
            f"{saturation_spend_band * 100:.0f}% band. On the band alone it "
            f"{would_have}. NOT a clear reading"
        )
    else:
        saturation_fired = new_reach_change <= -saturation_flag

    print("signals")
    print(f"  {'fatigue.ctr_decline_flag':<28}{'FIRED' if ctr_fired else 'clear'} ({fmt_pct(ctr_change)})")
    print(f"  {'fatigue.frequency_rise_flag':<28}{'FIRED' if freq_rise_fired else 'clear'} ({fmt_pct(freq_change)})")
    if saturation_state:
        print(f"  {'fatigue.saturation_flag':<28}{saturation_state}")
    else:
        print(f"  {'fatigue.saturation_flag':<28}{'FIRED' if saturation_fired else 'clear'} (new reach {fmt_pct(new_reach_change)}, spend {fmt_pct(spend_change)})")
    print(f"  {'fatigue.frequency_ceiling':<28}{'FIRED' if ceiling_fired else 'clear'} ({cur['frequency']:.2f} against {frequency_ceiling:.1f})")
    print(f"  {'fatigue.cpm_rise_flag':<28}{'FIRED' if cpm_fired else 'clear'} ({fmt_pct(cpm_change)})")
    print()

    if saturation_blocked_by_spend:
        print(
            f"fatigue.saturation_flag was BLOCKED BY ITS SPEND-HOLD CONDITION, "
            f"which is a different state from the flag reading clear, and only "
            f"one of the two is evidence."
        )
        print(
            f"  The flag asks whether this creative is reaching fewer new "
            f"people FOR THE SAME MONEY. Spend moved {fmt_pct(spend_change)} "
            f"across the two windows, against a band of "
            f"{saturation_spend_band * 100:.0f}%, so the new-reach change and "
            f"the budget change cannot be told apart in this data. Less new "
            f"reach for less money is arithmetic; less new reach for the same "
            f"money is saturation."
        )
        print(
            "  This is the ordinary case, not an edge case. Under campaign "
            "budget optimisation the platform reallocates between ad sets and "
            "creatives continuously, so per-creative spend moving by a third "
            "across a fortnight is what normal delivery looks like. Expect "
            "this block to fire more often than the flag does."
        )
        print(
            "  It may NOT serve as the second signal fatigue.verdict_rule "
            "requires, and it may not be written up as the creative passing "
            "the saturation check. What settles it is a window in which spend "
            "held, or a per-creative spend cap for the length of one window; "
            "there is no way to recover the answer from the window above."
        )
        print()

    if ceiling_fired and ceiling_prior:
        print(
            f"WARNING: frequency was already above fatigue.frequency_ceiling in "
            f"the PRIOR window ({pri['frequency']:.2f}). Where the ceiling is "
            f"the only second signal available, fatigue.verdict_rule voids the "
            f"verdict: a flag that was on before the decline started did not "
            f"fire, it was already lit."
        )
        print()

    print(
        "Verdict is NOT produced here. fatigue.verdict_rule requires "
        "fatigue.ctr_decline_flag AND at least one of "
        "fatigue.frequency_rise_flag, fatigue.saturation_flag or "
        "fatigue.frequency_ceiling, in the same window and above "
        "fatigue.volume_floor. Apply it in the skill, with the reason written "
        "out. A signal printed as `not computable` or `BLOCKED BY SPEND HOLD` "
        "is not a signal that read clear, and neither can be the second signal "
        "a verdict rests on."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
