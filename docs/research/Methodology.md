# Performance analysis specification

**20 December 2026 · Proposed offline rules [R]**

## What the score measures

The primary question is how many marks the student earned on the tests they chose. A separate question is whether they improved on a comparable mix. A third, how they would perform on CET, cannot be answered reliably from these inputs. One learner's mark reflects skill, paper, conditions and random error. Even a simple model X = skill at date − form difficulty + error has two unknown effects per new form. A label supplies an ordering at best. If a learner labels the test after seeing marks, the label may partly restate the outcome.

Use all complete, compatible mocks including every provider and difficulty. Store marks unchanged. The default 2027 form has maxima M=(60,10,40,40). Store a pattern ID with each entry, defaulted by the selected series. If legacy forms are possible, require confirmation of the format once per series. A score of 8 in AR fits both formats. Date and score alone cannot identify the denominator.

Let x be a section score, g its personal goal and X the sum. G is the sum of four defined goals. Use the current goals for all displayed comparisons, labelled "against today's goals". Save dated goal versions if historical attainment is desired. Recompute on the selected history, ordered by test date then stable entry ID. Count one result per distinct sitting. Flag probable duplicates, and separate known repeats of an identical paper for a sensitivity check. Never exclude a low score on performance grounds.

## Dashboard contract

The minimums and windows are configurable display safeguards, without evidence of a CET-specific optimal threshold. Use the same operations on x as on X for section averages, trends, stability, best/worst and hit rates. Use all history unless a window is specified. Report units, period and sample size on every tile.

| Display and purpose | Formula | Inputs | Minimum | Read with care |
|---|---|---|---|---|
| Raw dots, actual trajectory | X=sum(x_j) | complete sections | 1 | Colour by difficulty. A lower mark alone cannot establish decline. |
| Current card, recent level | mean(last min(5,n) X) | ordered totals | 1, provisional below 5 | All providers and labels count equally. Show n and maximum. |
| All-history reference | sum(X)/n | totals | 1 | Old results can mask change. |
| Typical result | median(X) | totals | 3 | Middle ordered value, average middle pair for even n. Less sensitive to extremes. |
| Target bars, distance | G=sum(g_j), gap=max(0,G−current) | targets and current | 1 | Surplus can offset another section. Show separate deficits too. |
| Section progress, fair scale | p_j=100 mean_recent(x_j)/M_j | marks and maxima | 1 | One mark moves a short section more. |
| Section achievement | 100 mean_recent(x_j)/g_j | marks and positive target | 1 | Over 100 means above goal. Undefined at zero. |
| Priorities, missing marks | d_j=max(0,g_j−mean_recent(x_j)) | marks and goals | 1 provisional, 5 preferred | Sort by d_j descending. Show 100 d_j/M_j for proportional deficit. |
| Strength and weakness | argmax and argmin p_j | section histories | 3 | Show ties. Measures observed share, not skill or topic mastery. |
| Frequency, repeatability | 100 count(X>=G)/n | totals and fixed goal | 1 fraction, 5 for rate | Apply separately to each section and all four together. Show denominator. |
| Range, extremes | min(X), max(X) | totals | 1 | Show dates and labels. Extremes depend on n. |
| Consistency, spread | s=sqrt(sum((X−mean(X))²)/(n−1)) | recent totals | 2 defined, 5 displayed | Use 100s/M across sections. Lower spread may accompany low marks. |
| Change, adjacent blocks | mean(last 5)−mean(previous 5) | ordered totals | 10 | No overlap. Changing mock mix can reverse the sign. |
| Provider comparison, context | mean(X given provider), n | provider and total | 3 per provider | Show date range and label mix. Selection effects prevent a quality ranking. |
| Matched change, optional | sum(w_h*(mean_new,h−mean_old,h)) | two blocks and labels | 3 per shared cell per block | Show coverage. Hidden when overlap is insufficient. |
| Slope, optional | sum((i−mean(i))*(X−mean(X)))/sum((i−mean(i))²) | ordered totals | 10 | Marks per mock, sensitive to outliers and scheduling. No extrapolation. |
| Review flag, optional | outside [Q1−1.5 IQR,Q3+1.5 IQR] | sorted totals | 12 | Verify entry. Never remove automatically. |

## Worked section report

Hypothetical 2027 mocks from two providers, ordered earliest first. Goals are 45, 8, 30 and 32. The total goal is 115.

| Mock | Provider | Level | LR | AR | QA | VARC | Total |
|---|---|---|---:|---:|---:|---:|---:|
| 1 | A | Hard | 40 | 6 | 24 | 30 | 100 |
| 2 | B | Easy | 44 | 8 | 27 | 31 | 110 |
| 3 | A | Medium | 46 | 7 | 28 | 32 | 113 |
| 4 | B | Hard | 43 | 8 | 25 | 31 | 107 |
| 5 | A | Easy | 47 | 9 | 31 | 33 | 120 |

| Section | Mean | Share of max | Goal reached on average | Missing marks | Deficit as share of max | Hits |
|---|---:|---:|---:|---:|---:|---:|
| LR |44|73.33%|97.78%|1|1.67%|2/5|
| AR |7.6|76%|95%|0.4|4%|3/5|
| QA |27|67.5%|90%|3|7.5%|1/5|
| VARC |31.4|78.5%|98.13%|0.6|1.5%|2/5|

Current mean 550/5 = 110/150, median 110, best 120, worst 100. Sample SD = √(218/4) ≈ 7.38 marks. Mean goal attainment 95.65%, total hits 1/5, gap 5. Latest mock cleared the goal by 5. QA is the first review priority by marks and relative gap. VARC leads on percentage of maximum. No data identifies which QA topics need work.

The gap of the mean differs from the mean of gaps. The latter is (15+5+2+8+0)/5 = 6 marks. A separate mock (50,8,25,32) reaches 115 while missing QA by 5. Use both the total hit and the all-sections hit. A fractional deficit is an average. For the next test use the integer goal directly. One mark changes AR by 10 percentage points and LR by 1.67, so show counts alongside percentages.

## Comparing difficulty fairly

**Small samples.** Hard 100 and Easy 110 give 105/150, with gaps of 15 and 5 against 115. The observed difference is ten. Either performance could reflect greater skill. No estimated ordering is justified. Show both markers and label counts. If a user experiments with a hard-form allowance b, the gap difference closes at b=10 and reverses above 10. This is sensitivity analysis only. No evidence selects b. Multipliers create score-dependent bonuses and ceiling artefacts. Lowering a goal embeds a similar assumption. Keep personal goals fixed.

**Optional comparison with a stable difficulty mix.** Use two consecutive non-overlapping blocks of 12 complete forms. Define h by difficulty. Where there is sufficient history, separately repeat using provider × difficulty to test provider mix. Decide grouping before looking at the result. Keep cells with at least three observations in each block. Require at least two shared levels for a mixed comparison and at least 75% coverage of each block. Otherwise withhold the mixed result. A single shared level may be reported by name. These thresholds control sparsity, without guaranteeing precision.

For shared cells H set w_h=(n_old,h+n_new,h)/sum_H(n_old+n_new). Compute B_t=sum_H w_h mean(X_t,h). Display Δ=B_new−B_old in marks with raw change, included counts and excluded groups. Each B is a weighted average inside the original bounds. This compares periods under identical composition and never rewrites a mock. A changing reference mix makes consecutive rolling comparisons unsuitable for chaining. For a longer line freeze the first eligible reference weights and suppress any block missing the required support. Do not apply a whole-test difficulty offset to sections.

| Difficulty | Earlier n | Earlier mean | Recent n | Recent mean | Shared weight |
|---|---:|---:|---:|---:|---:|
| Easy |6|120|3|123|9/24|
| Medium |3|110|3|113|6/24|
| Hard |3|95|6|98|9/24|

Earlier raw mean = 1335/12 = 111.25. Recent raw mean = 1296/12 = 108. Raw change −3.25. With the same weights the two means are 108.125 and 111.125, so matched change is +3. Every group improved. The recent block contains more hard tests. If all older tests were Easy and all newer tests Hard, no matched comparison exists. If only Easy and Hard are present in both periods the same formula works with those two levels. A provider change within levels can still bias the result.

Show cell spreads and coverage. As a diagnostic under independent sittings and fixed weights, approximate SE(Δ) = sqrt(sum_h w_h²(s_new,h²/n_new,h + s_old,h²/n_old,h)). Means alone cannot supply it. If every cell SD in the example were 8, SE would be about 3.42 marks. A three-mark shift would be small relative to that noise. Repeated practice, linked forms and evolving labels can invalidate independence. Avoid significance badges.

## When external data arrives

- **Same-form percentile.** If a documented reference cohort has 420 of 500 first sittings at or below the score, inclusive rank is 84. Record the provider tie convention. A reported percentile remains specific to its participants. Keep a separate panel. Averaging ranks cannot produce a CET percentile.
- **Z-score.** For a specific version with comparable cohort, z=(X−μ)/σ. Hard 100 against 85±15 gives +1. Easy 110 against 105±10 gives +0.5. The first is stronger relative to its own group. These are invented examples. Require σ>0, matching scale and version, known participant count, sampling rules and test conditions. Skew and ceiling effects make normal-CDF translations risky. Reject small or self-selected groups for cross-provider ranking unless comparability is demonstrated. Do not estimate a form SD from this learner's results.
- **Historical references.** Compare with a prior personal median for the same label and provider when at least five earlier comparable forms exist. For example 100−92=+8 against earlier Hard and 110−112=−2 against earlier Easy. Show dates. These are changes from different baselines. No common scale follows. Avoid building a bonus from lifetime means, which can penalize learning if harder tests come later.
- **Equating.** ETS [J] discusses common-item and equivalent-group designs. Neither is present here. A vendor mean alone cannot isolate form difficulty from cohort strength. Keep benchmark features disabled unless provenance and comparability can be audited offline.

## Other summaries and edge conditions

A trailing five has equal weights and drops an observation abruptly. A weighted alternative uses ranks 1 through k from oldest to newest and divides sum(i X_i) by k(k+1)/2. For the five examples it gives 1687/15 ≈ 112.47. EMA initializes at X₁ and updates E_t=αX_t+(1−α)E_previous. With α=2/(5+1), the next value after 100 and 110 is 103.33. Both emphasize recent labels and have no demonstrated advantage here. Use one simple mean. For optional slope use i=1…n, including same-day sittings in stable order. Compare to zero descriptively. For quartiles interpolate sorted zero-based positions (n−1)p at p=.25,.75. IQR=Q3−Q1. Skip the flag when IQR=0. Inspect even plausible extremes.

- Zero results yield unavailable, never zero. One result has no variability. Two results provide a difference with little stability. Identical repeated scores give SD zero. Keep full precision until display, then round half up.
- Missing is distinct from zero. Reject marks or goals outside [0,M], invalid labels and fractional scores for +1 forms. Hold incomplete entries outside complete-test statistics. Allow a standalone section history only when clearly identified. Unset goals disable dependent metrics. Exclude a zero goal from priority and goal-rate comparisons, while retaining zero in the total if explicitly set.
- Preserve original date, provider spelling and pattern version. Normalize provider aliases with confirmation. Recompute after backdated edits. Show a warning if a provider or difficulty dominates a comparison. Do not interpret provider averages as causal effects.
- Use separate 200 and 150 histories. A secondary descriptive view may compare percentages by section. For a legacy vector (50,20,30,35), raw is 135/200 = 67.5%. A 2027-weighted share would be (60×50/75+10×20/25+40×30/50+40×35/50)/150 = 66.67%. This is composition only. Neither timing nor content is equated. Suppress this view by default.
