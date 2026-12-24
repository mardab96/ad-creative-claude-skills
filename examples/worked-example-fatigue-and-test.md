# Worked example: a creative that may not be tired, a hook that wins the click and loses the money, and three refusals

Five runs against the sample data in this folder, plus the refusal paths. Each
is chosen because the obvious answer is the wrong one, which is the only kind
of example worth shipping. All account data here is invented for illustration.

Every number below is reproducible: the commands are exactly what produced the
output, and the thresholds are the ones in `../references/ad-creative-thresholds.md`. Both
scripts read that file at run time and print the values they resolved, so a
number changed there changes the output rather than leaving the script quietly
disagreeing with its own documentation.

---

## Run 1: `creative-fatigue-read-ad-creative` on a creative everyone had written off

Input: `sample-creative-daily.csv`, 28 days of one Meta creative, 20 July to
16 August 2026. The account manager wants to switch it off. Link CTR is
visibly down and the ad has been live a month.

### 1a. The plain documented command

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily.csv
```

Output:

```
metric             current       prior      change
impressions        296,944     280,589
link clicks          2,666       3,475
spend             3,315.33    2,535.33       30.8%
link CTR            0.0090      0.0124      -27.5%
CPM                  11.16        9.04       23.6%
frequency             1.35        1.35        0.0%

signals
  fatigue.ctr_decline_flag    FIRED (-27.5%)
  fatigue.frequency_rise_flag clear (0.0%)
  fatigue.saturation_flag     not computable: no --new-reach or --lifetime-reach supplied, and new reach cannot be derived from a daily impressions/reach export
  fatigue.frequency_ceiling   clear (1.35 against 3.0)
  fatigue.cpm_rise_flag       FIRED (23.6%)
```

### 1b. The same file with window-level reach supplied

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily.csv \
    --window-reach 123727,127540
```

Output:

```
metric             current       prior      change
impressions        296,944     280,589
link clicks          2,666       3,475
spend             3,315.33    2,535.33       30.8%
link CTR            0.0090      0.0124      -27.5%
CPM                  11.16        9.04       23.6%
frequency             2.40        2.20        9.1%

signals
  fatigue.ctr_decline_flag    FIRED (-27.5%)
  fatigue.frequency_rise_flag clear (9.1%)
  fatigue.saturation_flag     not computable: no --new-reach or --lifetime-reach supplied, and new reach cannot be derived from a daily impressions/reach export
  fatigue.frequency_ceiling   clear (2.40 against 3.0)
  fatigue.cpm_rise_flag       FIRED (23.6%)
```

The frequency row is the only one that moves between the two runs, and it moves
a long way: 1.35 against 2.40. Trust the second. Without `--window-reach` the
script sums daily reach, which counts the same person on Tuesday and again on
Thursday as two people, overstates reach and therefore understates frequency.
The script prints that warning itself in run 1a. The two numbers passed in run
1b, 123,727 and 127,540, are deduplicated window reach taken by setting the
date range to each window in turn and reading the reach column; they are not in
the daily file and cannot be derived from it.

This matters more than a presentation detail. At 1.35 the creative looks nowhere
near the ceiling and at 2.40 it is closer to it, and both readings are being used
to decide whether the same ad is tired. A frequency reading near
`fatigue.frequency_ceiling` computed from summed daily reach is `needs_data`,
not a clear signal.

### 1c. Pulling new reach, and the answer that is not an answer

The third candidate second signal, `fatigue.saturation_flag`, needs new reach:
the people reached in a window who had not been reached by this creative before
it. There is no report called "new reach" to go and find. What there is, is
reach over a date range, deduplicated across whatever range you ask for. So you
read the creative's lifetime-to-date reach at three cut-off dates and subtract:

- 275,000 reached from the creative's first day through 16 August, the end of
  the current window;
- 215,000 through 2 August, the end of the prior window;
- 120,000 through 19 July, the day before the prior window began.

Pass them most recent first and the script does the subtraction:

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily.csv \
    --window-reach 123727,127540 \
    --lifetime-reach 275000,215000,120000
```

```
frequency             2.40        2.20        9.1%
new reach           60,000      95,000      -36.8%

new reach from lifetime-to-date readings: current = 275,000 - 215,000 = 60,000, prior = 215,000 - 120,000 = 95,000.

signals
  fatigue.ctr_decline_flag    FIRED (-27.5%)
  fatigue.frequency_rise_flag clear (9.1%)
  fatigue.saturation_flag     BLOCKED BY SPEND HOLD: new reach fell 36.8% while spend moved 30.8%, outside the 20% band. On the band alone it would have fired. NOT a clear reading
  fatigue.frequency_ceiling   clear (2.40 against 3.0)
  fatigue.cpm_rise_flag       FIRED (23.6%)
```

**New reach fell 36.8%, past the 30% the flag looks for, and the flag still did
not fire.** `fatigue.saturation_flag` carries a spend-hold condition: the fall
counts only while spend holds within 20%. Spend here moved 30.8%, so the run is
blocked rather than answered, and the script says which of the two it is:

```
fatigue.saturation_flag was BLOCKED BY ITS SPEND-HOLD CONDITION, which is a different state from the flag reading clear, and only one of the two is evidence.
```

The reason the wording matters is that a blocked signal and a clear signal look
identical in a summary written a week later. Clear means the question was asked
and the answer was no. Blocked means the fall is sitting there in the data and
cannot be separated from the budget change that happened alongside it. Less new
reach for less money is arithmetic. Less new reach for the same money is
saturation. This window cannot tell you which.

**And this is the ordinary case, not an edge case.** Under campaign budget
optimisation the platform reallocates between ad sets and creatives
continuously, so per-creative spend moving by a third across a fortnight is what
normal delivery looks like. Expect the block more often than the flag. The pack
ships this sample knowing it can never fire the flag, because pretending
otherwise would teach a reading that the accounts they work on will almost never
produce. What settles it is a window in which spend held, or a per-creative
spend cap for the length of one window. There is no way to recover the answer
from the window above.

### The verdict, and the reading it competes with

**No fatigue verdict is available.** `fatigue.verdict_rule` requires
`fatigue.ctr_decline_flag` and at least one of `fatigue.frequency_rise_flag`,
`fatigue.saturation_flag` or `fatigue.frequency_ceiling`, in the same window.
Only the CTR flag fired, on a link CTR fall of -27.5% against a flag set at
25%. Frequency rose 9.1%, well inside the 40% rise flag, and
2.40 is under the 3.0 ceiling. Saturation is blocked rather than clear, and a
blocked signal cannot be the second signal a verdict rests on.

Two readings fit these numbers, and the file states both.

**Reading A, the one this example prefers: a delivery and auction change, not a
tiring creative.** CPM is up 23.6% while frequency is flat, which is the shape of
the same creative being served to different people at a higher price.

**Reading B, which produces an identical shape: the creative IS tiring, and
delivery is reallocating it into cheaper, worse-matched inventory.** As response
falls, the auction wins the impressions nobody else wants at the top of the
market and buys them lower down it, where the audience converts less and the
frame is worse. Falling CTR with rising blended CPM and flat frequency is
exactly what that looks like from a daily export. Nothing above distinguishes
the two, and the 36.8% new-reach fall does not either, because the spend hold
blocks it.

Both are labelled `hypothesis`, per `reporting.no_causal_read_from_export`: an
export shows what happened, never why.

**What would separate them.** Three pulls, in order of how cheaply they settle it:

1. **A fortnight with steadier spend, then the same three lifetime-to-date reach
   readings again.** If new reach is down 30% or more while spend holds within
   20%, `fatigue.saturation_flag` fires and reading B gains its second signal.
   Run 1c shows why the current window cannot do this: the fall is already
   visible and is unusable.
2. **The placement breakdown for both windows.** If the impression mix has moved
   towards Audience Network and Reels while feed share fell, reading B has its
   mechanism. If placement mix is flat and CPM rose across every placement, that
   points at reading A.
3. **CPM for the ad set's other creatives over the same two windows.** If they
   all rose by roughly 23.6%, the auction moved under everything and this
   creative is not special. If only this one rose, the creative is being priced
   differently and reading B is the better bet.

`sample-creative-daily-saturation.csv` in this folder is what step 1 looks like
when it resolves. It is a different creative, on a broad prospecting audience,
whose new reach fell 44.0% while spend held within 2.0%, so the flag has both
halves of what it asks for. Its three lifetime-to-date reach readings are
130,400, 108,900 and 70,500:

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily-saturation.csv \
    --lifetime-reach 130400,108900,70500
```

```
new reach from lifetime-to-date readings: current = 130,400 - 108,900 = 21,500, prior = 108,900 - 70,500 = 38,400.

signals
  fatigue.ctr_decline_flag    FIRED (-33.3%)
  fatigue.frequency_rise_flag clear (0.8%)
  fatigue.saturation_flag     FIRED (new reach -44.0%, spend 2.0%)
  fatigue.frequency_ceiling   clear (1.32 against 3.0)
```

That is the CTR flag plus a second signal in the same window, above the volume
floor, which is what `fatigue.verdict_rule` asks for. Frequency there is 1.32,
nowhere near the ceiling, which is exactly why the ceiling is useless as the
second signal on broad prospecting and why `fatigue.saturation_flag` exists. The
verdict itself still belongs in the skill, with the reason written out.

Until at least one of those is pulled, the honest output on the creative in
1a to 1c is `investigate`, and the thing being investigated is delivery, not
the creative.

**Confidence: `low`.** Spend rose from 2,535.33 to 3,315.33 inside the window,
which is +30.8%, and a spend change of that size inside the comparison window
forces `low` on its own. Rate comparisons across a window whose budget moved by
a third are reading the budget as much as the creative. That same 30.8% is what
blocks the saturation signal, so one budget change costs two readings.

**Why this matters more than the verdict.** Switching this creative off would
have produced a real, visible improvement in the ad set's average CTR, because
the replacement would launch into the old, cheaper part of the auction for a
week. The account would have learned a lesson that may not be true, and it might
have thrown away a creative that never stopped working. It might equally have
retired a creative that was genuinely finished. The point of the two readings is
that the export cannot tell you which, and a verdict written as though it could
is the failure this pack exists to stop.

**Missing data.** A window with steadier spend, and the placement breakdown for
both windows. Either would move this row above `low`. The budget question is
already answered: the export shows spend up 30.8%, so no separate check is
needed.

**What this could not see.** `reporting.no_causal_read_from_export`, as above.
If the campaign uses Dynamic Creative or Advantage+ creative asset variations,
`reporting.no_creative_level_placement_cost` applies and the placement pull in
step 2 will not resolve at creative level at all.

**One threshold this run did not check.** `fatigue.refresh_floor` was printed as
NOT CHECKED, because no `--last-edit` date was supplied. The span of rows in a
file is not the same thing as days since the last creative change, and an ad
edited on 10 August would put half of the current window inside its learning
period. Pass the edit date to check it:

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily.csv \
    --last-edit 2026-08-14
```

That exits with status 2 and refuses to compute any signal, because 3 days of
settled delivery is under the 7-day floor.

---

## Run 2: `creative-test-readout-ad-creative` on a four-variant hook test

Input: `sample-creative-test.csv`, four hooks, one changed element each, judged
on conversions per link click, with spend per variant.

```
python3 scripts/test_readout.py examples/sample-creative-test.csv
```

Output:

```
excluded before delivery share: hook D social proof (29 conversions), below
test.volume_floor (50 conversions). Not a result of any kind; dropped from the
compared set and out of the impression total below.
delivery share (test.impression_share_skew, floor 15% of test impressions)
  control                    412,000    33.9%
  hook B price led           398,000    32.8%
  hook C time led            405,000    33.3%

test.assignment_rule: variants co-existing in one ad set are not randomly
assigned. Meta allocates impressions by predicted performance and to different
people, so this readout is capped at `medium` confidence whatever the numbers
below say. `high` requires the platform's own A/B test tool or separate cells.

multiple comparisons: 2 non-control variant(s) read against one control, each at 95%.
  family-wise false positive rate, uncorrected: 1 - 0.95^2 = 9.8%. That is the
  chance at least one variant clears test.statistical_gate on noise alone.
  correction applied: Sidak. Per-comparison alpha 2.5321%, critical value
  z=2.2365, against z=1.9600 for a single comparison. test.statistical_gate and
  every minimum detectable difference below use the corrected value.

cost per acquisition (money.relevance_floor, a 10% move required to justify a budget change)
variant                       spend  conversions       CPA  vs control
control                    6,600.00           66    100.00           -
hook B price led           7,400.00           71    104.23       +4.2%  INSIDE FLOOR
hook C time led           10,528.00           94    112.00      +12.0%  COSTS MORE
hook D social proof        3,000.00           29    103.45       +3.4%  INSIDE FLOOR

variant                 conversions      rate  vs control  min detectable  verdict
----------------------------------------------------------------------------------
control                          66    0.0128       +0.0%               -  control
hook B price led                 71    0.0122       -4.6%           37.1%  tie: fails test.material_gap AND test.statistical_gate
hook C time led                  94    0.0189      +47.3%           43.2%  ahead on rate, FAILS money.relevance_floor: costs 12.0% MORE per acquisition
hook D social proof              29    0.0126       -1.6%           49.1%  needs_data: under test.volume_floor

NO BUDGET MOVE: no variant clears all three gates. A variant needs
test.material_gap, test.statistical_gate AND money.relevance_floor in the same
run before money.budget_step_cap has anything to size.
```

**Four rows in the file, three of them actually compared, and not one of them
moves a budget.**

- **Hook D is out before the delivery-share check runs, not because of it.**
  29 conversions sits under `test.volume_floor` (50), so the script drops it
  from the compared set and from the impression total the remaining arms are
  judged against, the same way `delivery.never_delivered_floor` would if the
  data to compute it were in this file. Its row still prints further down,
  `needs_data` at `low` confidence, but it is not a fourth arm of this test.
- **Delivery share is checked next, on the three arms still in the
  comparison.** The lowest of those is 32.8%, above the 15% floor. That check
  runs before any gap is computed, because unequal delivery confounds the arms
  rather than adding noise to them. Run 5 below shows what it does when it
  fires.
- **Hook C is the case this whole readout exists for.** It is 47.3% ahead of
  control on 94 conversions, both arms clear `test.volume_floor`, and 47.3% sits
  above its own minimum detectable difference of 43.2%, so the rate difference
  is both worth acting on and actually there. And it costs 112.00 to acquire a
  customer against the control's 100.00, which is 12.0% worse. It wins the click
  and loses the money. On the two rate gates alone this row is the winner of the
  test, the control gets switched off, and cost per acquisition on the ad set
  goes up on the strength of a readout that looked like a win. That is what
  `money.relevance_floor` is a third gate for.
- **The next move on hook C is not the budget.** A hook that lifts conversions
  per click by 47.3% while raising cost per acquisition is buying its clicks
  dearer than it converts them, so the question is the cost per click and what
  happens after the click, not how much money to put behind it.
- **Hook B is a tie, not a small loss.** 4.6% is inside `test.material_gap`, and
  it is also far inside the 37.1% that would be needed to distinguish it from
  zero at this sample size, after the correction. It fails both rate gates.
  Writing it up as "the price-led hook underperformed by five percent" is the
  failure that gate exists to stop.
- **Hook D is `needs_data`, and its rate is a trap.** Its conversion rate is
  0.0126, near enough level with the control, which reads like a clean tie. It
  is 29 conversions. Under `test.volume_floor` no verdict above `low` confidence
  is reportable, and the honest output is that this variant did not run long
  enough, not that it matched.

**Two comparisons, not three.** `test.concurrent_variant_cap` allows four
variants read against one control, but hook D never entered the comparison, so
this is two comparisons, not three, and two comparisons judged at 95% each
carry a 9.8% chance that at least one clears the gate on noise alone. The
script applies a Sidak correction, moves the critical value from 1.9600 to
2.2365, and says so in the output. The visible cost is in the `min detectable`
column: hook C needs 43.2% rather than the 37.9% it would have needed
uncorrected, and its 47.3% only just survives. Sidak is exact only for
independent comparisons and these share one control, so the correction is
conservative rather than exact: it errs towards calling a real winner a tie,
which is the safer error when the output moves money.

**Confidence ceiling.** Every row above is capped at `medium`, whatever the
gaps look like, because these four variants co-existed in one ad set and
`test.assignment_rule` says that is not random assignment. The script prints
that line on every readout rather than leaving it to be remembered.

**Approval gates.** Cutting hook B needs a human yes, because the readout does
not support cutting it. Nothing in this pack pauses an ad or moves a budget.

**What this could not see.** Whether `test.one_change_rule` actually held. The
export shows four names and four sets of numbers; it does not show whether hook
C also changed its thumbnail. Cost per acquisition also inherits whatever
`conversions` means on this account: where the money question is purchases
rather than all primary actions, pull purchases and run it again. Both are
`assumption`, and they are why even a variant clearing all three gates gets a
step rather than a switch.

---

## Run 3: what a supported budget move looks like, and the same test without spend

`sample-test-money-winner.csv` is one challenger against a control that clears
all three gates. It exists so the money gate is seen passing as well as
refusing: a gate only ever observed refusing is indistinguishable from one that
is wired shut.

```
python3 scripts/test_readout.py examples/sample-test-money-winner.csv \
    --ad-set-budget 5000
```

```
cost per acquisition (money.relevance_floor, a 10% move required to justify a budget change)
variant                       spend  conversions       CPA  vs control
control                    6,500.00           65    100.00           -
hook H outcome led         7,600.00           95     80.00      -20.0%  COSTS LESS

variant                 conversions      rate  vs control  min detectable  verdict
----------------------------------------------------------------------------------
control                          65    0.0130       +0.0%               -  control
hook H outcome led               95    0.0190      +46.2%           37.8%  ahead of control: clears test.material_gap, test.statistical_gate AND money.relevance_floor

BUDGET MOVE SUPPORTED: hook H outcome led at -20.0% cheaper per acquisition.
  Recommended step under money.budget_step_cap: move no more than 20% of the
  current ad set budget, which on the 5,000.00 supplied is 1,000.00, and no more
  than one step per 14 days (test.min_runtime).
```

Hook H acquires a customer 20.0% cheaper than the control, past the 10% that
`money.relevance_floor` asks for, so all three gates are clear and a budget step
is on the table. The step is capped: on the 5,000.00 ad set budget supplied, no
more than 1,000.00 in one move, and no second move for a fortnight.

Note the difference from hook C in run 2. The rate gap is almost identical,
46.2% against 47.3%, and the two runs end in opposite places, because one
acquired customers for 80.00 and the other for 112.00. The rate columns cannot
see that difference at all.

The minimum detectable difference here is 37.8% rather than run 2's 46.2%, on
comparable volume, because this file holds one comparison and needs no
correction. Adding two more challengers to a test raises the bar the winner has
to clear. That is a real cost of running four cells, and it is worth knowing
before the test is designed rather than after it is read.

### The same two variants with no spend column

`sample-test-no-spend.csv` is that file with the spend column removed, which is
what most exports handed over by an agency look like.

```
python3 scripts/test_readout.py examples/sample-test-no-spend.csv
```

```
cost per acquisition: NOT SUPPLIED. The input has no `spend` column, so no
variant has a cost per acquisition and money.relevance_floor cannot be evaluated
for any of them.

variant                 conversions      rate  vs control  min detectable  verdict
----------------------------------------------------------------------------------
control                          65    0.0130       +0.0%               -  control
hook H outcome led               95    0.0190      +46.2%           37.8%  ahead on rate: clears test.material_gap AND test.statistical_gate, money.relevance_floor NOT COMPUTABLE

NO BUDGET MOVE: cost per acquisition was not supplied, because the input CSV has
no `spend` column. This readout therefore cannot recommend a budget move,
whatever the rate gates above say.
```

Identical rate figures, and the readout stops short of a budget recommendation
rather than handing back a bare winner. The two files in this section are the
same two variants: one of them was worth a budget step and the other cannot be
told apart from hook C in run 2, which was worth a warning. The only thing that
separates those outcomes is a column of spend.

---

## Run 4: the apparent winner that is inside noise

Input: `sample-test-small-sample.csv`. One challenger against a control, both
clearing `test.volume_floor` at 50 and 62 conversions, delivery split evenly.

```
python3 scripts/test_readout.py examples/sample-test-small-sample.csv
```

Output:

```
variant                 conversions      rate  vs control  min detectable  verdict
----------------------------------------------------------------------------------
control                          50    0.0500       +0.0%               -  control
hook E urgency led               62    0.0620      +24.0%           40.3%  tie: fails test.statistical_gate only, inside noise at this sample size, run it longer
```

**A 24.0% lift, above `test.material_gap`, on volume that clears the floor, and
it is still a tie.** The minimum detectable difference at 1,000 link clicks per
arm is 40.3%, and below that figure an observed gap cannot be told apart from
zero at 95% confidence. The lift here sits well below it. On a fixed-gap rule
this row reads as a winner at `high` confidence, the control gets switched off, and the account
carries an untrue lesson about urgency-led hooks into every brief that follows.

**The verdict says WHICH gate failed, and that is the whole point.** Failing the
statistical gate alone means run it longer: the difference may well be real and
there is not yet enough data to see it. Failing the material gap alone means
stop, the difference is real and too small to be worth a budget change. Failing
the money gate, as hook C did in run 2, means the rate difference is real and
worth having and the variant still costs more per sale, so the next move is the
offer or the destination. Three gates, three different next actions, and
collapsing any of them into one word costs you the move.

The mirror case is in `sample-test-large-sample.csv`: 5,000 conversions per arm
and a 6.0% difference, against a minimum detectable difference of 3.9%. That one
clears the statistical gate and fails the material gap, and the script says so
in those words. A fixed-gap rule throws it away as a tie without ever noting
that the difference is real. Its cost per acquisition moved 3.8%, inside
`money.relevance_floor`, so the money gate agrees with the material gap here and
nothing moves.

**What the minimum detectable difference is not.** It is a critical difference
at the observed sample sizes: the gap at which the comparison would reach the
critical value in force for that run, corrected or not. It is not a power
calculation and says nothing about how likely a repeat run at the same size
would be to find a real difference of that size. The script prints that limit
under the table.

---

## Run 5: the refusal paths

Both scripts refuse rather than guess when the input cannot carry an answer, and
each refusal names what is missing.

**Delivery skew voids the comparison outright.** `sample-test-skewed-delivery.csv`
holds a challenger that looks like a large, well-powered winner: 60 conversions
on 1,200 clicks against 66 on 5,150, which is a gap of well over 100%. It took
10.0% of the test's impressions.

```
python3 scripts/test_readout.py examples/sample-test-skewed-delivery.csv
```

```
delivery share (test.impression_share_skew, floor 15% of test impressions)
  control                    900,000    90.0%
  hook G founder story       100,000    10.0%  BELOW FLOOR

VOID: hook G founder story at 10.0% sits below test.impression_share_skew. No
gap is reported, because the arms did not run against the same audience at the
same time.
```

Exit status 2, and no gap, no rate comparison, no cost per acquisition and no
verdict is printed at all. That is deliberate: below this share the arms were
confounded by allocation rather than merely noisy, and no conversion count
repairs it. Printing the gap with a warning attached would put a number on the
screen that somebody will quote later.

**Volume below the fatigue floor stops every signal.**
`sample-creative-daily-lowvolume.csv` has a link CTR fall of 33.3% and a
frequency rise of 44.2%, which on their own would fire two signals and produce a
fatigue verdict. It has 9,800 impressions in each window against a floor of
20,000.

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily-lowvolume.csv
```

```
BLOCKED: fatigue.volume_floor requires 20,000 impressions in EACH window. This
creative has 9,800 current and 9,800 prior. NO SIGNAL MAY FIRE below the floor,
so none is evaluated

signals
  fatigue.ctr_decline_flag    not evaluated: under fatigue.volume_floor
  fatigue.frequency_rise_flag not evaluated: under fatigue.volume_floor
  fatigue.saturation_flag     not evaluated: under fatigue.volume_floor
  fatigue.frequency_ceiling   not evaluated: under fatigue.volume_floor
  fatigue.cpm_rise_flag       not evaluated: under fatigue.volume_floor

This is a volume gap, not a finding. Do not report it as a pass, and do not
report the creative as healthy.
```

**Half of new reach is not new reach.** Two lifetime-to-date readings give the
current window only, and the saturation signal is a change across two windows,
so the script names the third reading it needs rather than comparing the one
figure it has against nothing.

```
python3 scripts/fatigue_curve.py examples/sample-creative-daily-saturation.csv \
    --lifetime-reach 130400,108900
```

```
new reach           21,500         n/a         n/a
  fatigue.saturation_flag     not computable: new reach for the current window only. The signal is a CHANGE in new reach, so it needs the prior window too
```

**Too few days is a data gap, not a pass.** Truncate the daily file to fifteen
rows and the fatigue script exits with status 2 and prints:

```
INCONCLUSIVE: 15 days supplied, 28 needed for a 14-day comparison.
No fatigue signal is computable.
This is a data gap, not a finding. Do not report it as a pass.
```

That last line exists in all of these refusals because an empty result and a
failed result look identical on a terminal, and the empty one gets read as good
news. The same distinction is what separates `BLOCKED BY SPEND HOLD` in run 1c
from a saturation signal reading clear, and it is the single idea this pack
returns to most often.
