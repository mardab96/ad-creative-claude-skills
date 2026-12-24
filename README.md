# 16 Claude Skills for Ad Creative

Full guide: [16 Claude Skills for Ad Creative](https://adlume.co/blog/ad-creative-claude-skills/) on the AdLume blog.

A pack of 16 production-ready Claude Skills for the creative half of paid
media: writing search and social copy, writing and ranking video hooks,
checking claims before launch, and reading whether a creative is tired, a test
is readable, or a losing ad lost for a reason you can act on.

Five of them write copy. Eleven of them judge it. None of them log into an
account, upload an asset, publish an ad, pause an ad or move a budget. They
read exports and drafts you already have and hand you a decision.

## What is inside

### Writing

| # | Skill | Folder | What it answers |
|---|---|---|---|
| 1 | Search headline set | `search-headline-set-ad-creative` | What goes in this Responsive Search Ad, what gets pinned, and which headlines are the same headline twice? |
| 2 | Paid social primary text | `paid-social-primary-text-ad-creative` | What survives the point where a feed reader stops reading? |
| 3 | Video hook lines | `video-hook-lines-ad-creative` | What are the first three seconds, spoken, on screen and in shot? |
| 4 | Funnel stage variants | `funnel-stage-variants-ad-creative` | This angle works cold. What changes for warm and retargeting, and what must not? |
| 5 | Offer and proof line | `offer-and-proof-line-ad-creative` | What is the actual offer, what proof carries it, and what removes the risk of saying yes? |

### Preparing

| # | Skill | Folder | What it answers |
|---|---|---|---|
| 6 | Creative brief from account data | `creative-brief-from-account-data-ad-creative` | What should the next production round make, according to what already ran? |
| 7 | Winning ad teardown | `winning-ad-teardown-ad-creative` | Why does this ad work, and which part of it transfers to a different account? |
| 8 | Angle inventory | `angle-inventory-ad-creative` | How many arguments has this account genuinely tested, once the duplicates collapse? |

### Checking, before it runs

| # | Skill | Folder | What it answers |
|---|---|---|---|
| 9 | Claim safety review | `claim-safety-review-ad-creative` | Which lines in this copy state something nobody can evidence? |
| 10 | Ad to landing page match | `ad-to-landing-page-match-ad-creative` | Does the page deliver the promise the ad made, where the arriving reader can see it? |
| 11 | Asset coverage check | `asset-coverage-check-ad-creative` | Is there enough variety live to learn anything from a week of spend? |

### Reading what happened

| # | Skill | Folder | What it answers |
|---|---|---|---|
| 12 | Creative fatigue read | `creative-fatigue-read-ad-creative` | Is this creative tired, or did the audience get small and the auction get expensive underneath it? |
| 13 | Creative test readout | `creative-test-readout-ad-creative` | Did a variant win, or is this a tie that should be reported as a tie? |
| 14 | Losing ad diagnosis | `losing-ad-diagnosis-ad-creative` | Was it the hook, the offer, or the delivery? |
| 15 | Early signal cut | `early-signal-cut-ad-creative` | Most of these will never reach a readable sample. Which do I cut now, and what am I willing to lose by doing it? |
| 16 | Weekly creative readout | `weekly-creative-readout-ad-creative` | What do I ship, cut and test this week, in words a client will read? |

## Where to start

Run `angle-inventory-ad-creative` first on any account you have inherited. It
is the cheapest skill in the pack and it usually resets the question. Accounts
that feel like they have tested everything have typically tested one argument
fifteen ways, and every later skill gives a better answer once that is known.

After that: `asset-coverage-check-ad-creative` to see whether the account can
learn at all, then whichever of the writing skills the gap points at.

If something is already going wrong, start at
`creative-fatigue-read-ad-creative` rather than at a rewrite. The most common
expensive mistake in creative work is replacing an ad that never stopped
working.

## How to install

### You do not need Claude Code

Start here, because the install below is the slowest way in and most people do
not need it. **Every skill is a markdown file and a markdown file is a prompt.**
Open any `SKILL.md` on GitHub, copy the whole thing, paste it into Claude,
ChatGPT or whatever you already use, then paste your export or your draft copy
underneath. That is most of the value with none of the setup.

The only parts that genuinely need a terminal are the two Python scripts, and
only two of the sixteen skills call them.

### Claude Code, for the full install

```bash
git clone https://github.com/mardab96/ad-creative-claude-skills.git
mkdir -p ~/.claude/skills/scripts
cp -r ad-creative-claude-skills/*-ad-creative \
      ad-creative-claude-skills/references \
      ad-creative-claude-skills/examples \
      ~/.claude/skills/
cp ad-creative-claude-skills/scripts/fatigue_curve.py \
   ad-creative-claude-skills/scripts/test_readout.py \
   ~/.claude/skills/scripts/
```

Three of those blocks are not optional and it is worth knowing why:

- `references` holds every number the skills cite. Without it the thresholds do
  not resolve and the skills fall back to inventing values, which is the exact
  failure they exist to prevent.
- `scripts/fatigue_curve.py` and `scripts/test_readout.py` are the two helpers
  that two skills call. The self-test and the validator are not copied: you run
  them from the cloned folder (see below), so they never overwrite another
  pack's files in `~/.claude/skills/`.
- `examples` holds the sample exports the worked example runs against.

`AGENTS.md` stays in the cloned repo. It is the contributor guide. Every rule a
skill needs at run time, including the rule that a failed claim safety review
blocks everything downstream of it, is written inside the skills themselves, so
the installed folders work without it.

Start a new Claude Code session afterwards. Skills activate on their own when
the conversation matches their description.

**Upgrading from an earlier install.** This version renames `references/thresholds.md` to `references/ad-creative-thresholds.md` and `references/output-standard.md` to `references/ad-creative-output-standard.md`. Several packs in this series used the plain names, and a shared `~/.claude/skills/references/` kept whichever pack was installed last. The `cp` commands above add the new files and remove nothing, so older `thresholds.md` and `output-standard.md` files stay in place. Do not delete them blindly: they may belong to another pack or be your own edits. Other packs in this series (Landing Pages, LinkedIn, GTM, B2B, Marketing Workflows, Codex Sol) still ship their own `references/output-standard.md`, so keep that file if you use any of them.

Check each old file, with `thresholds.md` and then `output-standard.md` in place of `FILE`:

1. Hash the installed file: `shasum -a 256 ~/.claude/skills/references/FILE`.
2. Hash this pack's earlier copy from the repo history: `git -C ad-creative-claude-skills show $(git -C ad-creative-claude-skills rev-list -1 HEAD -- references/FILE)~1:references/FILE | shasum -a 256`.
3. Same hash: it is this pack's earlier file and this pack no longer cites it, so you may delete it by hand. Different hash, or you edited it: keep it, or move it to a backup folder.

### Other clients

Any client that reads `SKILL.md` files works. Point it at the cloned folder,
keeping `references/` and `scripts/` as siblings of the skill folders.

## How thresholds work

Every number in this pack lives in exactly one place:
`references/ad-creative-thresholds.md`. Skills cite it by key rather than restating the
value, so a threshold cannot drift between skills. The pack validator fails the
build if a skill restates a pinned value instead of citing its key.

Each entry is tagged:

- `[platform guidance]` - stated by Google, Meta or LinkedIn in their own
  documentation or interface.
- `[heuristic]` - a practitioner starting point. Recalibrate against the
  account's own history, and say which one you moved and why.

Skills cite the key, not the value, so you will not see tags inside a skill.
Follow the key into `references/ad-creative-thresholds.md` and the tag is there. If you
find a bare number in a skill's decision rules with no key behind it, that is a
bug. Open an issue.

Most of the numbers here are `[heuristic]`, and that is the honest label. There
is very little published platform guidance about creative, which is precisely
why so much creative advice is stated with a confidence nobody has earned.

## The three rules that do the most work

**Fatigue needs two signals, never one.** `fatigue.verdict_rule` requires a CTR
fall plus a second signal in the same window: frequency rising, new reach
falling, or the absolute frequency ceiling crossed. A CTR fall on its own is
usually the auction or the audience, and acting on it means retiring creative
that still works.

**A winner needs both gates.** `test.material_gap` asks whether a difference is
worth acting on. `test.statistical_gate` asks whether it is there at all. They
fail in opposite directions and either one alone produces a confident wrong
answer, so the readout applies both and tells you which one failed.

**Unequal delivery voids a comparison.** `test.impression_share_skew`. Paid
social does not split impressions evenly across the ads in an ad set, and early
allocation is sticky, so a variant that got a tenth of the test ran against
different people at a different time. That is a confound, not noise, and extra
sample does not fix a confound.

**Low spend is two different states.** A creative the platform never gave a
chance and a creative the platform looked at and declined to spend on are not
the same row, and the pack treats them differently:
`delivery.never_delivered_floor` excludes, `delivery.starved_flag` cuts. That
distinction is the difference between a tool that can speak about a
high-volume library and one that returns nothing on most of it.

## What it is calibrated for

Written for someone running paid social and search at agency or in-house scale,
reading exports weekly. Two places where your account may sit outside the
calibration, both stated because a threshold applied outside its band is worse
than no threshold:

- **Very high creative volume.** Shipping dozens of creatives a month means
  most of them never reach `test.volume_floor`, and the test readout will say
  so honestly and often. `early-signal-cut-ad-creative` exists for exactly that
  case and is the skill to reach for; it trades a stated error rate for a
  decision you can actually make.
- **Google Search.** `search-headline-set-ad-creative` is the Search skill.
  `creative-test-readout-ad-creative` cannot run on Responsive Search Ad assets,
  because Google reports Best, Good and Low labels rather than per-asset
  conversions. Most of the diagnostic apparatus in this pack, frequency, reach,
  CPM and placement, is paid-social shaped and says so where it applies.

## What these skills will not do

- They will not log into your ad account or publish anything.
- They will not invent a statistic, a customer quote, a review or a price to
  make a line land. Unsourced claims come back marked, not filled in.
- They will not tell you a competitor's ad works. A public ad library shows
  that an ad ran, and nothing else (`reporting.no_competitor_spend`).
- They will not name a winner inside `test.material_gap`, or declare fatigue on
  one signal, or read a test on a variant under `test.volume_floor`. They will
  say the data cannot carry the answer instead.

## If you already run one of the platform packs

Three of the free Google Ads, Meta Ads and LinkedIn Ads Claude Skills packs
contain a creative fatigue skill of their own, and one of them contains a
Responsive Search Ad copy generator. Installed alongside this pack, those are
genuine routing collisions: two skills with a legitimate claim on the same
question, and Claude will pick one of them without telling you which.

The division that works: **the platform packs own the platform's reporting
quirks, this pack owns the creative decision.** If the question is "what does
this Meta column actually mean", reach for the Meta pack. If the question is
"is this creative tired, and what do I do about it", reach for this one. If you
only want one of the two installed, name the other's folder explicitly when you
ask, or remove it.

This is stated here rather than papered over, because a routing collision that
nobody names is a wrong answer with a confident tone.

## Running the gates yourself

Run these from inside the cloned folder. The installer above does not copy them
into `~/.claude/skills/`, because other packs ship files with the same names.

```bash
cd ad-creative-claude-skills
python3 scripts/validate-skills.py   # structure, unique triggers, threshold citations
python3 scripts/selftest.py          # scripts, thresholds, samples and worked example agree
```

`selftest.py` earns its name by testing things a script cannot test about
itself. It recomputes the worked example's arithmetic by a second algebraic
route and asserts the scripts agree. It re-parses `references/ad-creative-thresholds.md`
independently and asserts both scripts resolved the same values, so changing a
number there turns the suite red instead of silently changing the code and its
test together. It asserts every transcript line quoted in the worked example is
a line a script really prints, because quoting a plausible number is the easiest
way for documentation to drift. And it asserts the refusal paths refuse: an
input that cannot carry an answer must exit non-zero and say so, because an
empty result and a failed result look identical on a terminal and the empty one
gets read as good news.

Three assertions have been checked by mutation so far: threshold normalization
in `validate-skills.py`, the below-threshold variant exclusion in
`test_readout.py`, and the key-list agreement between `AGENTS.md` and the
scripts. For each, the rule was broken on a scratch copy, the gate was
confirmed to go red, and the copy was discarded. The remaining assertions in
both gates have not been mutation-tested. A gate never seen to fail is not
known to be a gate — that standard currently applies to these three, not to
the suite as a whole.

Two things these gates do NOT do, said here rather than discovered later. They
cannot tell whether a worked example obeys its own skill's decision rules, so
an example that reaches a verdict the skill forbids will pass as long as it is
well formed. And the value check exempts the README, the changelog and the
worked examples, for reasons written in the code next to the exemption, so a
figure can go stale in those three places without turning anything red. The
worked examples are covered instead by the self-test's transcript check; the
README is not covered by anything.

## Licence

MIT. Use them, change them, ship them inside your own process.
