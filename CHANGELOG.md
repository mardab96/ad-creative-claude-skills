# Changelog

All notable changes to this pack. Dates are the day the change was made.

## [1.3.0] - 2026-10-12

Refresh.

### Changed
- README install block no longer copies `AGENTS.md`, `selftest.py` or `validate-skills.py` into `~/.claude/skills`.
- Invariants that two skills cited from a repo-only file are now stated inside those skills.

- Helper input guards now reject malformed metrics without inventing zeros; CVR inference names its required unique binary-outcome model, and fatigue comparisons reject duplicate, gapped, or edited windows.

### Fixed
- 2026-12-24: `test_readout.py` leaves out a `Total` row and says so. Before, it was read as a variant and raised the bar for every real variant. A variant on two rows stops the run.
- 2026-12-24: `fatigue_curve.py` stops on a negative or `nan` metric instead of printing a decline from it.
- 2026-12-24: both scripts stop on a count written `45.123` and ask for an export without separators. Before, a European thousands separator was read as a decimal point, so 45123 impressions became 45.
- `scripts/selftest.py` no longer renames `references/ad-creative-thresholds.md` or writes scratch files into `examples/` while it runs. The "missing thresholds file" case now runs against a throwaway copy of the two helper scripts, and the other scratch CSVs live in temporary folders. Before, `scripts/validate-skills.py` (or a second self-test run in the same folder) could fail at random during the few seconds the real file was moved. What the test proves is unchanged: both helpers still refuse to run without a thresholds file and name it.

### Renamed
- `references/thresholds.md` is now `references/ad-creative-thresholds.md` and `references/output-standard.md` is now `references/ad-creative-output-standard.md`, because other packs ship files with the old names and a shared install overwrote one with another. Every skill, script, example and the README cite the new names; the numbers and wording inside are unchanged.
- Upgrading: before deleting a `thresholds.md` or `output-standard.md` already in `~/.claude/skills/references/`, check which pack it came from (compare it with the file in each cloned pack, for example with `shasum`). Install the two renamed files next to it. Nothing here deletes the old ones for you.

## [1.2.0] - 2026-08-30

Second revision the same day, after the two practitioner reviews were re-run
against 1.1.0 and scored it 8/10 and 7/10. Nothing here was found by reading
the pack; all of it came from someone trying to use it on a real account shape.

### Changed
- **delivery.spend_share_floor, the old single key, split into `delivery.never_delivered_floor`,
  `delivery.starved_flag` and `delivery.ranking_floor`.** The single floor
  marked twelve of fifteen live creatives unreadable on a high-volume ad set and
  forbade every skill from saying anything about them. Worse, its premise was
  wrong: delivery allocates by predicted performance trained on the creative's
  own early response, so repeated non-allocation is the platform's verdict on
  the creative, not an absence of one. Starved creatives now get a real `cut` at
  `low` confidence and go ON the cut list.
- **`early.hold_rate` no longer uses ThruPlay.** ThruPlay is completion or
  fifteen seconds, whichever comes first, so it means completion on a short ad
  and fifteen seconds on a long one. Taking an ad set median across both and
  cutting at 0.6x it produced noise. It is now the 50% video play, which is
  length-relative by construction, computed inside `early.duration_band`, and
  gated by `early.median_stability_floor` so a median of three creatives cannot
  drive a cut.
- **`test.creative_enhancements_rule` and `test.assignment_rule` retagged
  `[heuristic]`.** Both stated the pack's inference in a `[platform guidance]`
  row, which is the exact defect version 1.1.0 corrected on the volume floor and
  then committed twice elsewhere. `test.assignment_rule` also overstated the
  mechanism: the arms are non-randomly overlapping, not disjoint.
- **`test.impression_share_skew` note corrected.** It said delivery "does not
  rebalance", which is false; the platform re-evaluates allocation continuously
  and a starved ad can pick delivery back up. What it does not do is even the
  arms out. The conclusion stands, the reasoning under it did not.
- **`coverage.ratio_set` dropped 1:1.** Meta feed serves 4:5 at full height, so
  a square is a production bill that buys nothing a 4:5 does not cover.

### Added
- `early.duration_band` and `early.median_stability_floor`.
- A blocking composition rule in `AGENTS.md`: any skill comparing a creative
  across two windows or across variants must establish which creative
  enhancements were enabled and when they changed. Version 1.1.0 wired that into
  two skills and left it out of the four others that break without it, including
  the fatigue read, where an enhancement switched on mid-window manufactures
  exactly the decline the skill exists to adjudicate.
- Money at the verdict that moves money: `money.relevance_floor` is now a third
  gate in the test readout, which previously judged a winner on conversions per
  click with no cost column in its input at all.
- A family-wise error line on multi-variant readouts, and the actual method for
  pulling new reach, which the saturation flag needs and no export carries.

### Fixed after the third review round, same day
- **`test.volume_floor` restated as a single per-variant total for the whole
  test.** Version 1.2.0 had restated it per week, and nothing implemented that:
  the export a readout runs on carries counts, not dates. The file said 100
  across a fortnight while every reader applied 50, and the self-test asserted
  the looser reading, which locked the discrepancy in. A threshold nothing can
  evaluate is worse than a looser one.
- **`validate-skills.py` builds its protected-value list from
  `references/thresholds.md` at run time.** It was a hand-written dict, which
  failed three ways at once: it guarded 16 of about 45 values, it still carried
  an entry whose key had been deleted, and it matched by plain substring, so
  "twenty-five per cent" and "three point zero" walked past it. The gate now
  folds spelled-out numerals, "per cent" and thousands separators before
  comparing, and sweeps `scripts/` and the companion documents too, which it
  never did. Three exemptions are stated in the code with their reasons.
- **The confidence scale is no longer test-shaped.** All five conditions for
  `high` were `test.*` keys, so nine skills had written their own paragraph to
  escape a scale that could not apply to them, and the pack's flagship fatigue
  read could never reach `high` for reasons unrelated to how well fatigue was
  read. It now states the principle and names three families with their own
  conditions. A skew failure also no longer lands on `medium`: it voids the
  comparison before a label is assigned.
- **`money.relevance_floor` owns every cost-per-acquisition comparison.** A
  15% gap was a tie in one skill and actionable in three others.
- Router boundaries added for three pairs no clause named, two composition
  rules wired into the skills that were supposed to implement them, and the
  README's claim that every assertion was mutation-checked replaced with what
  the gates actually cover and what they do not.

### Fixed in the gates
- `validate-skills.py` built its list of known keys by regexing the whole of
  `thresholds.md`, so a key deleted by replacement stayed "known" for as long as
  the replacing row's own note named it. It now parses the key column only, and
  fails if that column stops parsing.
- The validator now fails on a threshold no skill cites, because a rule someone
  meant to wire in and forgot looks identical from outside to dead weight.
- `AGENTS.md` described the previous set of script thresholds and the previous
  confidence rule for B2B accounts.

## [1.1.0] - 2026-08-30

Revision after three independent reviews before release: two practitioners
(an agency lead running six accounts, an in-house paid social buyer shipping
dozens of creatives a month) and one adversarial audit of the pack's own gates.
All three found the same class of defect, which is why this entry is long: the
pack asserted discipline it did not enforce.

### Added
- **Skill 16, `early-signal-cut-ad-creative`,** with its own `early.*` threshold
  block. Reason, in the buyer's words: the test readout returned `needs_data` on
  most of his library, and "that is not a decision, it is an abstention". This
  is the deliberate cheap-decision layer, `low` confidence by definition, and it
  states its own false-negative rate rather than hiding it.
- `test.statistical_gate`. A fixed relative gap with no relationship to sample
  size is not a significance test. At the pack's own volume floor a 20 per cent
  relative lift is inside noise, so the previous rule handed a `ship` verdict at
  `high` confidence to a difference that was not there, and threw away real
  differences on high-volume accounts. A winner now needs both gates and the
  output says which one failed.
- `test.impression_share_skew`, `test.assignment_rule`,
  `test.creative_enhancements_rule`. Delivery on paid social concentrates
  impressions and does not rebalance, variants in one ad set are not randomly
  assigned, and Advantage+ creative enhancements change the asset per
  impression. All three void or cap a readout that previously read as clean.
- delivery.spend_share_floor, named here without backticks because version
  1.2.0 split it into three keys and it no longer exists. A creative that never
  got delivered did not lose. Separating that row from a real loss is the
  difference between a cut list and a superstition.
- `fatigue.volume_floor`. The fatigue read was the only place in the pack with
  no volume condition at all, so a rate swing on a few thousand impressions
  could fire it.
- `fatigue.frequency_rise_flag` and `fatigue.saturation_flag`, plus a revised
  `fatigue.verdict_rule`. The absolute frequency ceiling discriminated in
  neither direction where the decision gets made: nobody reaches it on broad
  prospecting, everybody sits above it on retargeting.
- `money.relevance_floor` and `money.budget_step_cap`. The weekly readout
  claimed to say what to ship and cut while issuing no number about spend.
- `reporting.conversion_lag_bias` and an attribution-setting row in the
  denominators table.

### Changed
- `test.volume_floor` retagged `[heuristic]` and restated per week. It was
  tagged `[platform guidance]` while its own note admitted the per-variant
  application was the authors' choice, and it applied Meta's per-week figure
  across a fortnight, which is half as strict as the source it cited.
- `coverage.ratio_set` corrected. It claimed a missing 9:16 removes the vertical
  placements. It does not: with placement asset customisation off, the platform
  crops, letterboxes or pads, and you get served in a worse frame. Different
  defect, different fix, and it had been tagged as platform guidance.
- `reporting.no_creative_level_placement_cost` corrected. Placement breakdowns
  work on Advantage+ placements; what is restricted is combining breakdowns with
  dynamic creative asset variations. The old wording sent people looking for a
  report they can in fact pull.
- The old key coverage.stale_library_days (named here without backticks
  because it no longer exists) was replaced by `coverage.stale_spend_share`. The
  old key measured the age of the newest creative in the ad set, so it passed
  forever on exactly the high-volume accounts it was meant to catch.
- `test.concurrent_variant_cap` rescoped to the variants a readout will judge.
  The old version capped live ads on the reasoning that ad set budget splits
  evenly across them, which is not how delivery works.
- `funnel.click_session_loss_flag` split by platform. One number gave a false
  all-clear on Google and a false alarm on paid social.
- The confidence scale now writes out the B2B case explicitly, because
  `AGENTS.md` and `output-standard.md` had contradicted each other on it.

### Fixed in the gates themselves
- **Both helper scripts read their thresholds from `references/thresholds.md` at
  run time.** They previously hardcoded them, and an auditor mutated every value
  in the thresholds file while both gates stayed green. Until this change the
  claim that every number lives in one place was false.
- The refusal check in `validate-skills.py` was a word list. An auditor passed
  it with a worked example that invented a result and ended "nothing is missing
  from this read", on the word "missing". A refusal now has to cite the
  threshold key it refuses under, and asserting completeness is itself a
  failure.
- The trigger-overlap metric scored the boundary sentence as trigger text, so
  writing good disambiguation pushed a pair towards the fail line. It now stops
  at the boundary clause.
- The key-existence and path checks ran only on `*/SKILL.md`. They now cover
  `AGENTS.md`, `README.md`, `CHANGELOG.md`, `output-standard.md` and every
  worked example.
- Two skills applied the headline distinctness test while citing the angle key,
  which gives the opposite answer on the thresholds file's own example.
- `AGENTS.md` described two composition rules no skill implemented.

## [1.0.0] - 2026-08-30

First release. 15 skills, one shared threshold file, two helper scripts.
Superseded by 1.1.0 on the same day, before any public release.

### Added
- Five writing skills: search headline sets, paid social primary text, video
  hook lines, funnel stage variants, offer and proof lines.
- Three preparation skills: creative brief from account data, winning ad
  teardown, angle inventory.
- Three pre-launch checks: claim safety review, ad to landing page match, asset
  coverage check.
- Four result readers: creative fatigue read, creative test readout, losing ad
  diagnosis, weekly creative readout.
- `references/thresholds.md` as the single home for every number in the pack,
  each tagged `[platform guidance]` or `[heuristic]`.
- `references/output-standard.md`, including the two extra obligations that
  apply to skills producing public advertising copy: mark unsourced claims,
  and report what the skill declined to write.
- `scripts/fatigue_curve.py` and `scripts/test_readout.py`, so the two
  number-heavy skills stop eyeballing rate changes.
- `scripts/validate-skills.py`, which fails the pack when a skill restates a
  pinned threshold value, cites a key that does not exist, cites a relative
  path that does not resolve, or shares a routing trigger with a sibling.
- `scripts/selftest.py`, which recomputes the worked example's arithmetic by an
  independent route, asserts the scripts agree, and asserts the refusal path
  refuses.
- `examples/` with two sample exports and a worked example built on two cases
  where the obvious answer is the wrong one.

### Decisions worth recording
- **Fatigue requires two signals.** `fatigue.verdict_rule` was written after
  the first draft of the fatigue skill produced a fatigue verdict on a falling
  CTR alone, which is the single most expensive false positive in creative
  work: it retires ads that never stopped working.
- **Frequency is windowed, never lifetime.** Lifetime frequency only rises, so
  it will eventually prove fatigue on any ad old enough.
- **A gap inside `test.material_gap` is reported as a tie.** Not as a small
  win, not as a slight underperformance.
- **LinkedIn character limits are tagged `[heuristic]`, not
  `[platform guidance]`,** because LinkedIn does not publish the truncation
  point and it moves by device.
