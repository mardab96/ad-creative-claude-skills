#!/usr/bin/env python3
"""Sample-size, significance and gap arithmetic for a finished creative test.

Implements the gates that `creative-test-readout-ad-creative` applies, and
stops there. It does not name a winner, because naming a winner is a judgement
about whether the changed element explains the gap, and that belongs in the
skill where a human can argue with it.

Thresholds it reads, all defined in `references/ad-creative-thresholds.md`. The KEY is
named here and the VALUE is not, deliberately: a number typed into this
docstring is a second copy that drifts from the file the moment somebody edits
one and not the other. Every run prints the values it resolved, on the
`resolved:` line at the top of the output, so the current numbers are one
command away and are never taken from here.

  test.volume_floor           conversions required per variant, the floor below
                              which no verdict is reportable above `low`
  test.click_floor            link clicks required per variant, the CTR fallback
  test.material_gap           the BUSINESS floor: how large a relative
                              difference has to be before it is worth acting on
  test.statistical_gate       the READABILITY floor: the difference must clear
                              the minimum detectable difference at that
                              variant's own sample size, as a two-proportion
                              comparison at the confidence level the key names
  test.impression_share_skew  the share of test impressions below which a
                              variant's arm is confounded rather than noisy
  test.assignment_rule        co-existing variants are not randomly assigned
  test.concurrent_variant_cap how many variants may be READ as one test
  test.min_runtime            the minimum interval between budget steps
  money.relevance_floor       how far cost per acquisition must move before a
                              budget change is justified
  money.budget_step_cap       the largest share of an ad set budget one step
                              may move

Three gates, not two, and the output says which of the three a variant failed.

The rate failure, in both directions. A fixed relative gap without a
significance test hands a `ship` verdict at `high` confidence to a lift that
sits on `test.material_gap` and inside noise, which is what a handful of
conversions per arm produces. The same rule throws away a real difference on
thousands of conversions per arm as a tie, because the difference is small in
relative terms and unmistakable in absolute ones. `examples/` holds one sample
of each. Failing the statistical gate alone means run it longer; failing the
material gap alone means the difference is real and too small to be worth a
budget change.

The money failure, which the first two cannot see at all. Both rate gates are
computed on conversions per click. A variant can clear the material gap, clear
the significance gate, and still cost MORE per acquisition, because it bought
its clicks at a higher price. On rates alone that variant comes back as a
winner and moves budget the wrong way. So `money.relevance_floor` is a third
gate on any budget recommendation, and where the input carries no spend the
script says which decision it therefore cannot make rather than returning a
bare winner.

Multiple comparisons. `test.concurrent_variant_cap` allows several variants to
be read against one control, and N variants means N-1 comparisons. Each is
judged at the confidence level `test.statistical_gate` names, so the chance
that at least one clears on noise alone is 1 - (1 - alpha)^(N-1), which at the
cap is several times the level the gate advertises. The script computes that
rate from the resolved threshold, prints it, and applies a Sidak correction to
the critical value whenever there is more than one comparison, naming the
correction in the output.

`test.impression_share_skew` is checked first and voids the whole comparison,
because unequal delivery confounds the arms rather than adding noise to them,
and no amount of extra sample repairs it.

Standard library only. No scipy, no numpy: the uncorrected critical values are
hard-coded, corrected ones come from `statistics.NormalDist`, and the two are
cross-checked against each other at run time.

Input: a CSV with a header row and these columns, one row per variant:

    variant,impressions,link_clicks,conversions,spend

`spend` is optional and everything else is required. Without `spend` the two
rate gates still run and the money gate is reported as not computable, which is
a different output from a variant passing it.

Mark the control with the name `control`, or pass --control <name>. If no
control is identified the script uses the first row and says so.

Usage:
    python3 scripts/test_readout.py examples/sample-creative-test.csv
    python3 scripts/test_readout.py data.csv --control "hook A"
    python3 scripts/test_readout.py data.csv --metric ctr
    python3 scripts/test_readout.py data.csv --ad-set-budget 5000
"""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
from pathlib import Path
from statistics import NormalDist

REQUIRED = ["variant", "impressions", "link_clicks", "conversions"]
OPTIONAL = ["spend"]

THRESHOLDS_FILE = Path(__file__).resolve().parents[1] / "references" / "ad-creative-thresholds.md"

# The only numbers defined in this file rather than read from ad-creative-thresholds.md.
# They are not thresholds, they are the normal-distribution critical values
# that correspond to whatever confidence level test.statistical_gate names, and
# the level is checked against this table at run time.
Z_BY_CONFIDENCE = {90.0: 1.644854, 95.0: 1.959964, 99.0: 2.575829}


def two_sided_z(alpha: float) -> float:
    """Critical value for a two-sided test at significance level `alpha`.

    Uses `statistics.NormalDist`, which is standard library, so a corrected
    alpha does not need a new hard-coded row. The hard-coded table above is
    kept as an independent second route and the two are asserted equal for the
    uncorrected level at every run, in `check_critical_values`.
    """
    return NormalDist().inv_cdf(1 - alpha / 2)


def check_critical_values() -> None:
    """Two routes to the same number must agree, or the run stops."""
    for confidence, hard_coded in Z_BY_CONFIDENCE.items():
        derived = two_sided_z(1 - confidence / 100)
        if abs(derived - hard_coded) > 1e-5:
            raise SystemExit(
                f"the hard-coded critical value for {confidence:.0f}% is "
                f"{hard_coded}, and statistics.NormalDist gives {derived:.6f}. "
                f"These must agree; fix one before trusting any verdict."
            )


def sidak_alpha(alpha: float, comparisons: int) -> float:
    """Per-comparison alpha that holds the FAMILY-WISE rate at `alpha`.

    Sidak rather than Bonferroni because it is exact when the comparisons are
    independent, and because it is the algebraic inverse of the family-wise
    rate the script prints one line above it: 1 - (1 - alpha)^n. Bonferroni
    would be slightly more conservative and would not match the printed number.

    The comparisons here are NOT independent, since every variant is compared
    with the same control, so this is an approximation in the conservative
    direction rather than an exact correction. Stated in the output.
    """
    if comparisons <= 1:
        return alpha
    return 1 - (1 - alpha) ** (1 / comparisons)


def family_wise_rate(alpha: float, comparisons: int) -> float:
    """The chance of at least one false positive across `comparisons` tests."""
    return 1 - (1 - alpha) ** comparisons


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


def load(path: str) -> tuple[list[dict], bool]:
    """Rows, and whether the file carried a usable `spend` column.

    Spend is optional, and its absence is returned rather than silently
    defaulted to zero. A zero spend and an unsupplied spend produce very
    different cost per acquisition figures and only one of them is a fact.
    """
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        missing = [c for c in REQUIRED if c not in fields]
        if missing:
            raise SystemExit(f"missing column(s): {', '.join(missing)}")
        has_spend = "spend" in fields
        rows = []
        for line_no, raw in enumerate(reader, start=2):
            label = (raw["variant"] or "").strip().casefold()
            if label in {"total", "totals", "grand total"} or label.startswith("total:"):
                # The export's own sum is not a variant; counted as one it adds a
                # comparison and moves the critical value for every real variant.
                print(f"NOTE: totals row left out: row {line_no}", file=sys.stderr)
                continue
            try:
                for key in ("impressions", "link_clicks"):
                    # "45.123" is 45123 in a European export and 45.123 to float().
                    if re.fullmatch(r"\d{1,3}(\.\d{3})+", (raw[key] or "").strip()):
                        raise ValueError(
                            f"{key} {raw[key].strip()} looks like a thousands "
                            "separator; export without separators"
                        )
                row = {
                    "variant": (raw["variant"] or "").strip(),
                    "impressions": float(raw["impressions"]),
                    "link_clicks": float(raw["link_clicks"]),
                    "conversions": float(raw["conversions"]),
                    "spend": None,
                }
                if not row["variant"]:
                    raise ValueError("variant is blank")
                for key in ("impressions", "link_clicks", "conversions"):
                    if not math.isfinite(row[key]) or row[key] < 0:
                        raise ValueError(f"{key} must be a finite non-negative number")
                if row["link_clicks"] > row["impressions"]:
                    raise ValueError("link_clicks cannot exceed impressions")
                if row["conversions"] > row["link_clicks"]:
                    # Platform events can exceed clicks or be fractional; that
                    # is valid event reporting, but not a binomial CVR input.
                    row["cvr_binomial_compatible"] = False
                else:
                    row["cvr_binomial_compatible"] = True
                if has_spend:
                    cell = (raw.get("spend") or "").strip()
                    if cell == "":
                        raise ValueError(
                            "the file has a spend column and this row leaves it "
                            "blank. Fill it or remove the column; a blank is not "
                            "a zero"
                        )
                    row["spend"] = float(cell)
                    if not math.isfinite(row["spend"]) or row["spend"] < 0:
                        raise ValueError("spend must be a finite non-negative number")
                rows.append(row)
            except (ValueError, TypeError) as exc:
                raise SystemExit(f"row {line_no}: {exc}") from exc
    if len(rows) < 2:
        raise SystemExit("a test needs at least two variants")
    names = [row["variant"] for row in rows]
    repeated = sorted({name for name in names if names.count(name) > 1})
    if repeated:
        raise SystemExit(
            f"variant on more than one row: {', '.join(repeated)}. Sum each "
            "variant into one row for the whole test period first"
        )
    return rows, has_spend


def cost_per_acquisition(row: dict) -> float | None:
    """Spend divided by conversions. None when either side is unavailable."""
    if row["spend"] is None or not row["conversions"]:
        return None
    return row["spend"] / row["conversions"]


def successes_and_trials(row: dict, metric: str) -> tuple[float, float]:
    """The numerator and denominator the proportion is built from.

    cvr: conversions per link click. ctr: link clicks per impression.
    """
    if metric == "ctr":
        return row["link_clicks"], row["impressions"]
    return row["conversions"], row["link_clicks"]


def rate(row: dict, metric: str) -> float | None:
    successes, trials = successes_and_trials(row, metric)
    return successes / trials if trials else None


def two_proportion_z(
    s_a: float, n_a: float, s_b: float, n_b: float
) -> float | None:
    """Pooled two-proportion z statistic. None when it is not computable."""
    if n_a <= 0 or n_b <= 0:
        return None
    pooled = (s_a + s_b) / (n_a + n_b)
    if pooled <= 0 or pooled >= 1:
        return None
    standard_error = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    if standard_error == 0:
        return None
    return (s_a / n_a - s_b / n_b) / standard_error


def minimum_detectable_relative(
    s_a: float,
    n_a: float,
    s_b: float,
    n_b: float,
    baseline_rate: float | None,
    z_critical: float,
) -> float | None:
    """Smallest RELATIVE difference from the baseline that would clear 95%.

    This is the critical difference at the observed sample sizes, not a power
    calculation: it is the gap at which the z statistic would reach 1.96, so a
    difference below it cannot be distinguished from zero at this sample size.
    It says nothing about the chance of detecting a real difference of that
    size on a repeat run, which is what a power calculation would give.
    """
    if not baseline_rate or n_a <= 0 or n_b <= 0:
        return None
    pooled = (s_a + s_b) / (n_a + n_b)
    if pooled <= 0 or pooled >= 1:
        return None
    standard_error = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    return (z_critical * standard_error) / baseline_rate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path")
    parser.add_argument("--control")
    parser.add_argument(
        "--metric",
        choices=["cvr", "ctr"],
        default="cvr",
        help="cvr = conversions per link click (default). ctr = link clicks "
        "per impression, judged against test.click_floor instead.",
    )
    parser.add_argument(
        "--ad-set-budget",
        type=float,
        help="current ad set budget for the period, used only to state the "
        "money.budget_step_cap step in money rather than in percent. This "
        "script never moves a budget; it prints the step and stops.",
    )
    args = parser.parse_args()

    check_critical_values()

    cells = load_threshold_cells()
    volume_floor = threshold_number(cells, "test.volume_floor")
    click_floor = threshold_number(cells, "test.click_floor")
    material_gap = threshold_number(cells, "test.material_gap") / 100
    impression_share_floor = threshold_number(cells, "test.impression_share_skew") / 100
    variant_cap = threshold_number(cells, "test.concurrent_variant_cap")
    min_runtime_days = int(threshold_number(cells, "test.min_runtime"))
    relevance_floor = threshold_number(cells, "money.relevance_floor") / 100
    budget_step_cap = threshold_number(cells, "money.budget_step_cap") / 100
    confidence = threshold_number(cells, "test.statistical_gate")
    if confidence not in Z_BY_CONFIDENCE:
        raise SystemExit(
            f"test.statistical_gate names a {confidence:.0f}% confidence level "
            f"and this script only carries critical values for "
            f"{sorted(Z_BY_CONFIDENCE)}. Add the value rather than approximating."
        )
    z_uncorrected = Z_BY_CONFIDENCE[confidence]
    alpha = 1 - confidence / 100

    rows, has_spend = load(args.csv_path)
    metric = args.metric
    if metric == "cvr":
        incompatible = [
            row["variant"] for row in rows if not row["cvr_binomial_compatible"]
        ]
        if incompatible:
            print(
                "needs_data: CVR significance uses a unique binary-success model "
                "(at most one counted outcome per click). These exports contain "
                "event counts above clicks: " + ", ".join(incompatible) + ". "
                "Use CTR here or supply a deduplicated binary-outcome export."
            )
            return 2
    floor_key = "test.click_floor" if metric == "ctr" else "test.volume_floor"
    floor = click_floor if metric == "ctr" else volume_floor
    floor_field = "link_clicks" if metric == "ctr" else "conversions"

    control = None
    if args.control:
        control = next((r for r in rows if r["variant"] == args.control), None)
        if control is None:
            raise SystemExit(f"no variant named {args.control!r}")
    else:
        control = next((r for r in rows if r["variant"].lower() == "control"), None)
    assumed_control = control is None
    if assumed_control:
        control = rows[0]

    print(f"file: {args.csv_path}")
    print(f"thresholds: {THRESHOLDS_FILE.name}, read at run time")
    print(
        f"resolved: test.volume_floor={volume_floor:,.0f} "
        f"test.click_floor={click_floor:,.0f} "
        f"test.material_gap={material_gap * 100:.0f}% "
        f"test.statistical_gate={confidence:.0f}% (z={z_uncorrected:.4f}) "
        f"test.impression_share_skew={impression_share_floor * 100:.0f}% "
        f"test.concurrent_variant_cap={variant_cap:.0f} "
        f"test.min_runtime={min_runtime_days}d "
        f"money.relevance_floor={relevance_floor * 100:.0f}% "
        f"money.budget_step_cap={budget_step_cap * 100:.0f}%"
    )
    print(f"metric: {metric} ({'link clicks / impressions' if metric == 'ctr' else 'conversions / link clicks'})")
    print(f"floor: {floor_key} = {floor:,.0f} {floor_field.replace('_', ' ')} per variant")
    if assumed_control:
        print(
            f"NOTE: no variant named 'control' and none passed with --control. "
            f"Assuming {control['variant']!r}. If that is wrong every gap below "
            f"is measured from the wrong baseline."
        )
    print(f"control: {control['variant']}")
    print()

    # --- test.impression_share_skew, checked before any gap is computed ------
    #
    # An arm that never reached `floor` (test.volume_floor for cvr,
    # test.click_floor for ctr) did not lose the test, it never entered it, per
    # workflow step 6 and AGENTS.md rule 4: it is dropped from the compared set
    # BEFORE the skew check and its impressions do not count in the
    # denominator the remaining arms are judged against. Dividing by every row
    # in the file, excluded arm included, is what let this script return VOID
    # on the skill's own Practical Example, where every remaining arm (A, B)
    # clears the skew floor once C's impressions are correctly out of the
    # denominator, and the skill's own text says Tie. Caught 2026-08-30.
    #
    # This script cannot evaluate `delivery.never_delivered_floor` or
    # `delivery.starved_flag` from this CSV: both need ad-set total spend and,
    # for the never-delivered floor, a target cost per acquisition, and neither
    # is a column this file carries. `floor`/`floor_field` (test.volume_floor
    # or test.click_floor, already resolved above for the chosen --metric) is
    # the one structural exclusion this script can compute from the columns it
    # is actually given, and it is what the worked example's numbers match.
    # A `delivery.*` exclusion computed by the skill from data outside this
    # CSV still has to be applied by dropping that row before this file is
    # built; this script only catches the volume-floor case on its own.
    excluded = [r for r in rows if r[floor_field] < floor]
    skew_rows = [r for r in rows if r[floor_field] >= floor]
    if excluded:
        names = ", ".join(
            f"{r['variant']} ({r[floor_field]:,.0f} {floor_field.replace('_', ' ')})"
            for r in excluded
        )
        print(
            f"excluded before delivery share: {names}, below {floor_key} "
            f"({floor:,.0f} {floor_field.replace('_', ' ')}). Not a result of "
            f"any kind; dropped from the compared set and out of the "
            f"impression total below."
        )
    total_impressions = sum(r["impressions"] for r in skew_rows)
    print(
        f"delivery share (test.impression_share_skew, floor "
        f"{impression_share_floor * 100:.0f}% of test impressions)"
    )
    skewed = []
    for row in skew_rows:
        share = row["impressions"] / total_impressions if total_impressions else 0.0
        marker = "  BELOW FLOOR" if share < impression_share_floor else ""
        print(f"  {row['variant']:<22}{row['impressions']:>12,.0f}{share * 100:>8.1f}%{marker}")
        if share < impression_share_floor:
            skewed.append((row["variant"], share))
    print()

    if skewed:
        names = ", ".join(f"{name} at {share * 100:.1f}%" for name, share in skewed)
        print(
            f"VOID: {names} sits below test.impression_share_skew. No gap is "
            f"reported, because the arms did not run against the same audience "
            f"at the same time. Delivery on paid social concentrates impressions "
            f"and does not rebalance, so this is confounding, not noise, and no "
            f"conversion count repairs it. Re-run the test with the variants "
            f"split into separate cells or in the platform's own A/B tool."
        )
        return 2

    # --- test.assignment_rule, a standing limit on every readout ------------
    print(
        "test.assignment_rule: variants co-existing in one ad set are not "
        "randomly assigned. Meta allocates impressions by predicted performance "
        "and to different people, so this readout is capped at `medium` "
        "confidence whatever the numbers below say. `high` requires the "
        "platform's own A/B test tool or separate cells."
    )
    print()

    # --- multiple comparisons -----------------------------------------------
    #
    # Every non-control row STILL IN THE COMPARED SET is one comparison against
    # the same control, and every one of them is judged at the same confidence
    # level. Counted from `skew_rows`, not `rows`: a variant excluded above for
    # sitting under the floor was never read as a test result (it is reported
    # as `needs_data` further down, outside this comparison), so it does not
    # inflate the correction applied to the arms that ARE being compared. Same
    # class of bug as the skew denominator above, caught the same way: the
    # skill's own Practical Example prints a minimum detectable difference of
    # 1.81 percentage points on B, computed from ONE comparison (B vs
    # control), and counting the excluded C here understated the corrected
    # critical value and overstated the minimum detectable difference in the
    # table below.
    # Read four variants as a test, which test.concurrent_variant_cap permits,
    # and you have made three comparisons: the chance that at least one of them
    # clears the gate on noise alone is not 5%, it is 14.3%.
    comparisons = len(skew_rows) - 1
    fwer = family_wise_rate(alpha, comparisons)
    per_comparison_alpha = sidak_alpha(alpha, comparisons)
    z_critical = two_sided_z(per_comparison_alpha)

    print(
        f"multiple comparisons: {comparisons} non-control variant(s) read "
        f"against one control, each at {confidence:.0f}%."
    )
    print(
        f"  family-wise false positive rate, uncorrected: "
        f"1 - {1 - alpha:.2f}^{comparisons} = {fwer * 100:.1f}%. That is the "
        f"chance at least one variant clears test.statistical_gate on noise "
        f"alone."
    )
    if comparisons > 1:
        print(
            f"  correction applied: Sidak. Per-comparison alpha "
            f"{per_comparison_alpha * 100:.4f}%, critical value z="
            f"{z_critical:.4f}, against z={z_uncorrected:.4f} for a single "
            f"comparison. test.statistical_gate and every minimum detectable "
            f"difference below use the corrected value."
        )
        print(
            f"  Sidak is exact only for INDEPENDENT comparisons. These share "
            f"one control, so they are correlated and this correction is "
            f"conservative rather than exact. It errs towards calling a real "
            f"winner a tie, which is the safer error here."
        )
    else:
        print(
            f"  correction applied: none. One comparison is already the "
            f"{confidence:.0f}% the gate was written for, so the critical "
            f"value stays z={z_critical:.4f}."
        )
    if len(skew_rows) > variant_cap:
        print(
            f"  WARNING: {len(skew_rows)} variants are being read as one test, "
            f"above test.concurrent_variant_cap of {variant_cap:.0f}. The "
            f"correction above still applies, but a family this size was not "
            f"what the cap intended and the surviving winner is more likely to "
            f"be the luckiest arm than the best one."
        )
    print()

    control_rate = rate(control, metric)
    control_successes, control_trials = successes_and_trials(control, metric)

    # --- money.relevance_floor, the third gate ------------------------------
    #
    # Both gates above are computed on a RATE. A variant that wins on
    # conversions per click can still lose on cost per acquisition, because it
    # bought its clicks at a higher price, and only one of those two pays.
    control_cpa = cost_per_acquisition(control)
    cpa_delta: dict[str, float | None] = {}
    if has_spend:
        print(
            f"cost per acquisition (money.relevance_floor, a "
            f"{relevance_floor * 100:.0f}% move required to justify a budget "
            f"change)"
        )
        money_header = (
            f"{'variant':<22}{'spend':>13}{'conversions':>13}{'CPA':>10}"
            f"{'vs control':>12}"
        )
        print(money_header)
        for row in rows:
            row_cpa = cost_per_acquisition(row)
            delta = None
            if row_cpa is not None and control_cpa:
                delta = (row_cpa - control_cpa) / control_cpa
            cpa_delta[row["variant"]] = delta
            marker = ""
            if row is not control and delta is not None:
                if delta >= relevance_floor:
                    marker = "  COSTS MORE"
                elif delta <= -relevance_floor:
                    marker = "  COSTS LESS"
                else:
                    marker = "  INSIDE FLOOR"
            spend_text = "n/a" if row["spend"] is None else f"{row['spend']:,.2f}"
            cpa_text = "n/a" if row_cpa is None else f"{row_cpa:,.2f}"
            delta_text = "-" if row is control or delta is None else f"{delta * 100:+.1f}%"
            print(
                f"{row['variant']:<22}{spend_text:>13}"
                f"{row['conversions']:>13,.0f}{cpa_text:>10}{delta_text:>12}{marker}"
            )
        print()
        print(
            "A POSITIVE `vs control` here is worse, not better: it is more "
            "money for the same acquisition. Cost per acquisition uses "
            "conversions as the campaign counts them, so it inherits whatever "
            "`conversions` means on this account; where the money question is "
            "purchases, pull purchases."
        )
    else:
        print(
            f"cost per acquisition: NOT SUPPLIED. The input has no `spend` "
            f"column, so no variant has a cost per acquisition and "
            f"money.relevance_floor cannot be evaluated for any of them."
        )
    print()

    header = (
        f"{'variant':<22}{floor_field.replace('_',' '):>13}{'rate':>10}"
        f"{'vs control':>12}{'min detectable':>16}  verdict"
    )
    print(header)
    print("-" * len(header))

    any_readable = False
    budget_moves: list[tuple[str, float]] = []
    money_blocked: list[str] = []
    money_failed: list[str] = []
    for row in rows:
        value = row[floor_field]
        row_rate = rate(row, metric)
        successes, trials = successes_and_trials(row, metric)
        clears_floor = value >= floor
        gap = None
        if row_rate is not None and control_rate:
            gap = (row_rate - control_rate) / control_rate

        z = None
        mdd = None
        if row is not control:
            z = two_proportion_z(successes, trials, control_successes, control_trials)
            mdd = minimum_detectable_relative(
                successes,
                trials,
                control_successes,
                control_trials,
                control_rate,
                z_critical,
            )

        material = gap is not None and abs(gap) >= material_gap
        significant = z is not None and abs(z) >= z_critical

        if row is control:
            verdict = "control" + ("" if clears_floor else "  [under floor]")
        elif not clears_floor or control[floor_field] < floor:
            verdict = "needs_data: under " + floor_key
        elif gap is None or z is None:
            verdict = "needs_data: rate not computable"
        elif material and significant:
            direction = "ahead" if gap > 0 else "behind"
            delta = cpa_delta.get(row["variant"])
            if not has_spend or delta is None:
                verdict = (
                    f"{direction} on rate: clears test.material_gap AND "
                    f"test.statistical_gate, money.relevance_floor NOT COMPUTABLE"
                )
                money_blocked.append(row["variant"])
            elif delta <= -relevance_floor and direction == "ahead":
                verdict = (
                    f"ahead of control: clears test.material_gap, "
                    f"test.statistical_gate AND money.relevance_floor"
                )
                budget_moves.append((row["variant"], delta))
            elif delta <= -relevance_floor:
                verdict = (
                    f"behind on rate despite being {abs(delta) * 100:.1f}% cheaper per "
                    "acquisition: conflicting metrics; no budget move supported"
                )
                money_failed.append(row["variant"])
            elif delta >= relevance_floor:
                verdict = (
                    f"{direction} on rate, FAILS money.relevance_floor: costs "
                    f"{delta * 100:.1f}% MORE per acquisition"
                )
                money_failed.append(row["variant"])
            else:
                verdict = (
                    f"{direction} on rate, FAILS money.relevance_floor: cost "
                    f"per acquisition moved only {delta * 100:+.1f}%"
                )
                money_failed.append(row["variant"])
            any_readable = True
        elif material and not significant:
            verdict = (
                "tie: fails test.statistical_gate only, inside noise at this "
                "sample size, run it longer"
            )
            any_readable = True
        elif significant and not material:
            verdict = (
                "tie: fails test.material_gap only, the difference is real and "
                "too small to act on"
            )
            any_readable = True
        else:
            verdict = "tie: fails test.material_gap AND test.statistical_gate"
            any_readable = True

        gap_text = "-" if gap is None else f"{gap * 100:+.1f}%"
        rate_text = "n/a" if row_rate is None else f"{row_rate:.4f}"
        mdd_text = "-" if mdd is None else f"{mdd * 100:.1f}%"
        print(
            f"{row['variant']:<22}{value:>13,.0f}{rate_text:>10}{gap_text:>12}"
            f"{mdd_text:>16}  {verdict}"
        )

    print()
    print(
        f"min detectable = the smallest RELATIVE difference from the control "
        f"that would reach the corrected critical value z={z_critical:.4f} at "
        f"that variant's own sample size. "
        "A `vs control` figure smaller than it cannot be told apart from zero, "
        "however large it looks. It is a critical difference, not a power "
        "calculation: it does not say how likely a repeat run would be to find "
        "a real difference of that size."
    )
    print()

    if control[floor_field] < floor:
        print(
            f"BLOCKED: the control itself is under {floor_key}. Every gap above "
            f"is measured against a baseline that cannot carry one. The test is "
            f"inconclusive regardless of how large the gaps look."
        )
    elif not any_readable:
        print(f"INCONCLUSIVE: no variant clears {floor_key} alongside the control.")
    else:
        print(
            "A gap clearing both rate gates is a readable difference, not a "
            "proven cause. Confirm test.one_change_rule held before attributing "
            "it to the changed element."
        )
    print()

    # --- the budget decision, which is the only one that moves money --------
    if not has_spend:
        print(
            "NO BUDGET MOVE: cost per acquisition was not supplied, because "
            "the input CSV has no `spend` column. This readout therefore "
            "cannot recommend a budget move, whatever the rate gates above "
            "say. A variant can clear test.material_gap and "
            "test.statistical_gate and still cost more per acquisition on a "
            "higher cost per click, and nothing in the file above would show "
            "it. Add a `spend` column per variant and run this again."
        )
    elif money_blocked:
        print(
            f"NO BUDGET MOVE: {', '.join(money_blocked)} cleared both rate "
            f"gates and has no computable cost per acquisition, which usually "
            f"means zero conversions or a blank spend. money.relevance_floor "
            f"is unevaluated for it, so no budget move is recommended."
        )
    elif budget_moves:
        names = ", ".join(
            f"{name} at {delta * 100:.1f}% cheaper per acquisition"
            for name, delta in budget_moves
        )
        print(f"BUDGET MOVE SUPPORTED: {names}.")
        step_text = f"{budget_step_cap * 100:.0f}% of the current ad set budget"
        if args.ad_set_budget:
            step_text += (
                f", which on the {args.ad_set_budget:,.2f} supplied is "
                f"{args.ad_set_budget * budget_step_cap:,.2f}"
            )
        print(
            f"  Recommended step under money.budget_step_cap: move no more "
            f"than {step_text}, and no more than one step per "
            f"{min_runtime_days} days (test.min_runtime). Larger steps "
            f"destabilise delivery and make the next readout unreadable."
        )
        print(
            "  This pack never moves a budget. It states the step and hands it "
            "to a person, and the confidence cap from test.assignment_rule "
            "still applies to the decision the step rests on."
        )
    else:
        print(
            f"NO BUDGET MOVE: no variant clears all three gates. A variant "
            f"needs test.material_gap, test.statistical_gate AND "
            f"money.relevance_floor in the same run before "
            f"money.budget_step_cap has anything to size."
        )
        if money_failed:
            print(
                f"  {', '.join(money_failed)} cleared both rate gates and "
                f"failed on cost per acquisition. That variant wins the click "
                f"and loses the money, so the next move is the offer or the "
                f"destination, not the budget. Shipping it on the rate gates "
                f"alone would raise cost per acquisition on a readout that "
                f"looked like a win."
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
