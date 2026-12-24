# How this pack behaves

Guidance for any agent running these skills. Sixteen prompts become a system
only if the order and the blocking rules below are honoured.

## The pack has a direction of travel

```
angle-inventory ──► creative-brief-from-account-data ──► the writing skills
       ▲                                                        │
       │                                                        ▼
weekly-creative-readout ◄── fatigue / test / losing-ad ◄── claim-safety + match + coverage
```

Read left to right when planning a month. Read right to left when something is
already wrong.

## Blocking rules

These are the places where one skill's answer invalidates another's. Apply them
without being asked.

1. **`claim-safety-review-ad-creative` blocks publication, not production.**
   Any copy produced by skills 1 to 5 that carries a `[claim: needs source]`
   marker is `approval_needed`, whatever else its verdict says. Never strip the
   marker to make an output look finished.
2. **A failed asset coverage check drops every creative verdict to `low`
   confidence.** If the ad set holds fewer than `coverage.angles_per_ad_set`
   distinct angles, a losing week cannot separate the angle from the execution,
   so `losing-ad-diagnosis-ad-creative` and `creative-test-readout-ad-creative`
   are reading noise with a story attached. Both skills carry this rule in their
   own decision rules; it is restated here as composition, not as its home.
3. **A fatigue verdict is void without a second signal.**
   `fatigue.verdict_rule`. If only the CTR flag fired, the honest output names
   that and routes to `investigate`, and no downstream skill may treat the
   creative as retired.
4. **Low spend is two different states and they get opposite verdicts.**
   A creative under `delivery.never_delivered_floor` genuinely never got a
   chance: excluded from every ranking, cut list and brief input, with its own
   row saying so. A creative that cleared minimum exposure and is STILL under
   `delivery.starved_flag` after three days is a different animal: delivery
   allocates by predicted performance, and that prediction is trained on the
   creative's own early response, so repeated non-allocation is the platform's
   read of the creative rather than an absence of one. That one gets a real
   `cut` at `low` confidence and goes ON the cut list. Collapsing the two, which
   this pack did until 2026-08-30, leaves a high-volume account with nothing to
   say about most of its live library. Separately, `delivery.ranking_floor`
   decides whether a creative may enter a COMPARISON at all, which is a
   different question from whether it gets a verdict.
5. **A comparison failing `test.impression_share_skew` is void before any gap
   is reported.** Unequal delivery confounds the arms; it does not merely add
   noise to them.
6. **A test readout inside `test.material_gap` never becomes a brief input.**
   `creative-brief-from-account-data-ad-creative` may only carry forward
   differences that cleared the gap. Ties are ties, and a brief built on ties
   is how an account tests for a year and learns nothing.
7. **An angle count is the collapsed count.** `coverage.angle_distinctness`
   applies before any skill counts angles, including the coverage check. The
   raw ad count is never the angle count.
8. **`weekly-creative-readout-ad-creative` composes, it does not re-derive.**
   When an input skill has not been run, it says which one is missing and what
   the readout therefore cannot state. It never fills the gap with a judgement
   of its own, and it never upgrades a confidence label on aggregation.
9. **Any skill comparing a creative across two windows, or across variants,
   must establish which creative enhancements were enabled and WHEN they
   changed.** `test.creative_enhancements_rule`. An enhancement switched on
   between two windows means the CTR decline being diagnosed belongs to a
   different asset, not to a tired one, and these get enabled account-wide by
   default. Unknown caps the read at `low`. This is a blocking rule rather than
   one skill's input because it breaks every comparison in the pack, and it was
   wired into only two skills until 2026-08-30.
10. **Everything in the `early.*` block is `low` by definition and may not be
   promoted.** `early-signal-cut-ad-creative` exists so that a high-volume
   account gets a decision rather than an abstention on the creatives that will
   never reach `test.volume_floor`. Its verdicts do not become brief inputs, do
   not enter a test readout, and do not turn into a finding when repeated.

## Where the arithmetic lives

Two skills must not do their own maths.

- `creative-fatigue-read-ad-creative` runs `scripts/fatigue_curve.py`, which
  reads `fatigue.window`, `fatigue.volume_floor`, `fatigue.ctr_decline_flag`,
  `fatigue.frequency_rise_flag`, `fatigue.saturation_flag`,
  `fatigue.frequency_ceiling`, `fatigue.cpm_rise_flag` and
  `fatigue.refresh_floor`. The script produces the signals; the skill produces
  the verdict, because `fatigue.verdict_rule` is a judgement that has to be
  written out where a human can disagree with it.
- `creative-test-readout-ad-creative` runs `scripts/test_readout.py`, which
  reads `test.volume_floor`, `test.click_floor`, `test.material_gap`,
  `test.statistical_gate`, `test.impression_share_skew`,
  `test.concurrent_variant_cap`, `test.min_runtime`, `money.relevance_floor`
  and `money.budget_step_cap`.

Both scripts parse those values out of `references/ad-creative-thresholds.md` at run time
rather than carrying their own copies, so changing a number there changes the
scripts. `scripts/selftest.py` asserts that agreement, which is the only version
of the single-home claim that survives someone editing the file.

**This list goes stale silently.** It went stale once already, on 2026-08-30,
when a revision added five thresholds and this section still described the
previous set. If you add a threshold to a script, add it here in the same edit.

A period-over-period rate change eyeballed across twenty-eight rows is wrong
often enough to matter, and it is wrong quietly. Run the script.

## Thresholds

`references/ad-creative-thresholds.md` is the only home for a number. A skill cites the
key. A script names, in its docstring, the keys it implements and the skill
that owns the verdict. `scripts/validate-skills.py` fails the pack if a skill
restates a pinned value, cites a key that does not exist, or cites a relative
path that does not resolve.

When you move a threshold for an account, say in the output which key you
moved, to what, and why. An unexplained recalibration reads as a fact.

## What each skill needs, in one line

A practitioner review lost an hour discovering that several skills cannot run
on Google Ads data. The division, stated plainly:

- **Paid social exports only** (need reach, frequency, CPM, placement, or
  video retention): creative fatigue read, early signal cut. **In practice this
  means Meta.** Every mechanism note in this pack (delivery concentration,
  creative enhancements, placement asset customisation, the learning period) is
  Meta's. LinkedIn gets the two character heuristics and little else, and early
  signal cut degrades there to `early.cost_multiple` alone, because LinkedIn
  does not report the video play metrics `early.hook_rate` and
  `early.hold_rate` need.
- **Google Search only**: search headline set. `creative-test-readout` cannot
  run on Responsive Search Ad assets at all, because Google reports Best, Good
  and Low labels rather than per-asset conversions.
- **Both platforms inside one skill**: asset coverage check. Its angle, format,
  ratio and creative-enhancement counts are paid social work, and its headline
  and description counts per ad group, read against
  `coverage.rsa_headline_floor`, are Google Search work. It runs on whichever
  of the two you supply and reports the half it could not count as
  `needs_data`, rather than passing an uncounted half as a clear one. Filing it
  as paid social only cost a reviewer an hour, because the Responsive Search Ad
  step in its workflow reads as a mistake until you notice the skill genuinely
  spans both.
- **Either platform, from an ad-level export**: creative test readout, losing
  ad diagnosis, creative brief from account data, angle inventory, weekly
  creative readout.
- **No export needed, works from copy and a page**: claim safety review, ad to
  landing page match, offer and proof line, funnel stage variants, winning ad
  teardown, video hook lines, paid social primary text. The last two are
  writing skills and ask for no export in their required input, whatever the
  platform. Video hook lines will read an existing hook's retention where the
  account happens to have it, which is a paid social export and is optional;
  without it the skill ranks on judgement and says so.

## Industry notes

The same skill produces different judgements by vertical. These are the shifts
worth knowing before applying a threshold as written.

- **Ecommerce.** Creative volume is high and cycles are short, so
  `coverage.stale_spend_share` is the key that bites here: a shop shipping
  thirty creatives a month always has a young newest asset while most of its
  money can still be riding three files from the spring. `test.volume_floor` is
  usually reachable inside `test.min_runtime`. Fatigue is genuinely common in
  this vertical, which is exactly why `fatigue.verdict_rule` matters: the place
  where fatigue is real is the place where it gets diagnosed on one signal.
- **B2B lead generation.** Volume is the constraint. Most ad sets never reach
  `test.volume_floor` on conversions inside `test.min_runtime`, so readouts run
  on `test.click_floor` instead. Read the confidence rule in
  `references/ad-creative-output-standard.md` exactly as written and do not soften it
  here: a variant under `test.volume_floor` is `low` on the conversion
  question, always. What the click floor buys is the right to state a
  CLICK-SIDE finding at `medium`, on the click-side question only, and to say
  which question was answered. Offline outcomes usually contradict the
  platform, and the contradiction is the finding.
- **SaaS and subscription.** The reported conversion is a trial or a demo
  booking, so creative that wins on the platform can lose on revenue.
  `losing-ad-diagnosis-ad-creative` should ask for downstream quality before
  attributing anything to the hook.
- **High-volume paid social.** Where an ad set carries a dozen or more live
  creatives, `delivery.ranking_floor` will exclude most of them from any
  comparison and that is correct, but `delivery.starved_flag` still gives each
  one a verdict. Read those two together or the pack looks silent on most of
  the library. `early.median_stability_floor` also bites here in the opposite
  direction: after the exposure and delivery steps the surviving set inside one
  `early.duration_band` is often too thin for a median, and a median of three
  numbers driving cut decisions is worse than no median.
- **Local and services.** Sample sizes are small enough that almost every
  difference sits inside `test.material_gap`. The useful work here is
  `ad-to-landing-page-match-ad-creative` and
  `claim-safety-review-ad-creative`, not testing.
- **Regulated categories.** Anything in `claims.restricted_topics` routes to
  the platform's own policy page. This pack never issues a compliance verdict,
  and no skill in it is a substitute for legal review.

## Hard limits, in one place

Nothing here logs in, uploads, publishes, pauses or spends. Nothing here writes
a claim the advertiser has not evidenced. Nothing here treats a competitor ad's
longevity as proof it performed (`reporting.no_competitor_spend`). Every
recommendation is a decision put in front of a person.
