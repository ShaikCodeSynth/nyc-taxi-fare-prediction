# Business Impact and Cost

What the model is worth, and what it costs to run, in numbers a sponsor can check.

**How to read this page.** Numbers marked **measured** come from the test month (March 2016,
11,845,326 trips) and are reproducible from `reports/tables/`. Numbers marked **assumed** are
inputs nobody has measured yet (for example how many riders cancel after a high quote); they are
shown as ranges so the decision does not hang on one guess, and the
[rollout plan](rollout_plan.md) says how each one gets measured.

---

## 1. The comparison

The alternative to the model is not "nothing": a team could ship a one-line rule in a day.
The fair comparison is the **baseline** from Stage 07: *$4.13 + $3.92 per straight-line mile*.

## 2. Quote quality per month - measured

Scaled to one month of trips (March 2016 volume):

| Per month | Baseline rule | **Model** | Change |
|---|--:|--:|--:|
| Quotes more than $2.50 off | 2,984,430 | **1,241,130** | **-1,743,300 (-58%)** |
| Over-quoted by more than $5 (risk: lost booking) | 204,851 | **25,195** | **-179,656 (-88%)** |
| Under-quoted by more than $5 (risk: complaint) | 695,685 | **335,039** | **-360,646 (-52%)** |
| Mean absolute error | $2.10 | **$1.19** | -43% |

The model makes **1.74 million fewer noticeably wrong quotes every month**. On top of that,
ADR-0006 removes the worst cases (trips over 20 miles) instead of quoting them.

## 3. What the fewer over-quotes are worth - assumed

An over-quote of more than $5 can make a rider cancel and book a competitor. The model avoids
**179,656** such quotes a month (**measured**). The share of them that would have cancelled is
**not known** (**assumed**), so the value is shown for three rates. Each saved booking is valued
at the mean test-month fare, **$12.60** (**measured**). This is a floor: 78% of the avoided
over-quotes are on trips of 5+ miles (**measured**), whose average fares are $31 or more.

| Riders who cancel after an over-quote of $5+ (**assumed**) | Bookings kept per month | Fare revenue kept per month | Per year |
|--:|--:|--:|--:|
| 10% | 17,966 | $226,000 | $2.7M |
| 25% | 44,914 | $566,000 | $6.8M |
| 50% | 89,828 | $1,131,000 | $13.6M |

Context: the test month carried **$149M** of metered fares (**measured**); even the 50% case is
under 1% of it. The number is meant to show the order of magnitude, not to promise revenue.

## 4. What the fewer under-quotes are worth - assumed

An under-quote of more than $5 means the meter ends well above the quote: a likely complaint,
a refund request or a dispute with the driver. The model avoids **360,646** of them a month
(**measured**). The cost per case is set by Customer Support and Finance:

> monthly saving = 360,646 × (share that contacts support) × (cost per contact + average goodwill refund)

Example only: if 5% contact support at $5 each, that is about $90,000 a month. The real inputs
come from Support's ticket data during the shadow phase.

## 5. Cost to run - measured and estimated

| Item | Value | Source |
|---|---|---|
| Memory per service process | 340 MB loaded, 560 MB peak while loading | **measured** (this laptop) |
| Start-up time | 8.6 s to load the model; first start on a new server also downloads 64.9 MB | **measured** |
| Time per quote | 22.6 ms median, 28.5 ms p95, 70.7 ms max over HTTP | **measured** (500 quotes) |
| Quotes one process can answer one after another | about 44 per second (1000 ms / 22.6 ms) | **derived** |
| Busiest hour (19:00) | 751,363 trips in the month = **6.7 trips per second** on average | **measured** |
| Quotes per booking (riders re-quote, compare) | 3 | **assumed** |
| Peak load to serve | about 20 quotes per second | 6.7 × 3 |

**Sizing:** one process covers the average busiest hour about 2x over. Production should run
**at least 2 processes** (one can fail or restart) on a machine with **2 GB of memory**, and a
load test with parallel requests must confirm the per-second figure first - the latency test sent
requests one at a time. At this size the compute cost is one small virtual machine; the model
is not the expensive part of the product.

**Training cost:** 81 minutes on one laptop CPU for 18.9 million trips (**measured**). Monthly
retraining fits on the same class of machine; no GPU is needed.

## 6. What it does not cover

- **Conversion uplift versus showing no price at all.** That is the main business case for upfront
  pricing and can only be measured with an A/B test (see the [rollout plan](rollout_plan.md)).
- **Current fares.** All values use 2016 prices. After retraining on current data, this page is
  re-run with the new month: the method stays, the numbers update.
- **Tolls, tips and surcharges** are outside the quote (Stage 01 scope).

## 7. Recommendation

The measured quality gain over the simplest alternative is large (58% fewer wrong quotes, 88%
fewer large over-quotes) and the running cost is small (one small server). The remaining
uncertainty is in the **assumed** rates, not in the model. Proceed to the
[shadow phase](rollout_plan.md) on current data, where those rates get measured before any rider
sees a quote.
