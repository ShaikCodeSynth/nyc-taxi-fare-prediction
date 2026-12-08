# Rollout Plan - from offline model to riders

How the quote goes live without risking revenue or trust: each phase has an entry condition,
what is measured, the exit criteria and a rollback. Nothing moves to the next phase on a date;
it moves when its criteria are met.

```mermaid
flowchart LR
    P0["0 · Retrain<br/>on current fares"] --> P1["1 · Shadow<br/>quote computed,<br/>not shown"]
    P1 --> P2["2 · A/B test<br/>5% of riders<br/>see the quote"]
    P2 --> P3["3 · Ramp<br/>25% → 50% → 100%"]
    P3 --> P4["4 · Run<br/>monthly monitoring"]
    P2 -. guardrail broken .-> RB["Rollback<br/>kill switch"]
    P3 -. guardrail broken .-> RB
    P4 -. alert .-> P0
```

---

## Phase 0 - Retrain on current fares *(prerequisite)*

The model learned 2016 fares. NYC fares have changed since, so the first step is the existing
pipeline on recent months - no new code.

- Rerun Stages 02-08 on the latest 3 months (train) and the month after (test), scored once.
- Rebuild the price ranges on the new validation week.
- **Exit:** all 7 Stage 01 targets met on the new test month; error table **per borough** added
  and reviewed for any borough far below the average (open item from the [model card](model_card.md)).

## Phase 1 - Shadow mode (4 weeks)

Every booking calls the quote service, the answer is **logged, not shown**. After the ride, the
meter fare is joined to the logged quote.

| Measured | Why |
|---|---|
| The 7 Stage 01 metrics on live trips | The offline score must hold on real traffic |
| The 16 monthly monitoring checks, run weekly | Prove the checks work before riders depend on them |
| Latency p95 and error rate under real load, with 2+ processes | Confirms the sizing in [business_impact.md](business_impact.md) |
| No-quote and refused share | The ADR-0006 rules must not block too many trips |
| Support tickets about price (current rate) | Baseline for the guardrail in Phase 2 |

**Exit criteria (all):** within ±$2.50 ≥ 80%, over-quote > $5 ≤ 5%, under-quote > $5 ≤ 5%,
p95 < 100 ms, service errors < 0.1%, no monitoring alert, sign-off from Product and Compliance
on how the quote and the range are labelled in the app.

## Phase 2 - A/B test (2 weeks, 5% of riders)

Riders are split at random **by rider ID** (one rider always sees the same experience).
Control: today's app (metered fare, no estimate). Treatment: quote and price range shown.

| Type | Metric | Rule |
|---|---|---|
| **Primary** | Booking conversion (bookings / price views) | Must improve, significant at 5% |
| Guardrail | Price-related support tickets per 1,000 rides | Stop if +25% versus control |
| Guardrail | Cancellations after the quote is shown | Stop if +10% versus control |
| Guardrail | Revenue per ride | Stop if -2% versus control |
| Guardrail | Under-quote > $5 rate on treatment rides | Stop if above 5% |
| Guardrail | Service p95 latency, error rate | Stop if p95 ≥ 100 ms or errors ≥ 0.5% for 15 minutes |

**Sample size.** For a conversion rate *p* and a smallest useful lift *d*, each group needs about
*n = 16 · p(1-p) / d²* bookings (80% power, 5% significance). Example (**assumed** *p* = 60%,
*d* = 1 point): 38,400 bookings per group. At March 2016 volume (about 382,000 trips a day),
5% of riders reach that in about 2 days; the test still runs **2 full weeks** so that every
weekday and both weekends are covered. The decision is taken once, at the end - no stopping early
because the primary metric looks good (guardrails may stop it early).

**Exit:** primary metric up with statistical significance, no guardrail broken.

## Phase 3 - Ramp (25% → 50% → 100%)

Each step lasts at least one full week with the same guardrails. The A/B split stays in place
with a 5% holdout group that never sees the quote, so the effect can be measured for a full quarter.

## Phase 4 - Run

- The monthly monitoring (16 checks) runs on every month of quotes and meter fares.
- **Retrain rule** (fixed in Stage 10): any alert → retrain; warnings two months in a row → investigate.
- Every retrain goes back through Phase 0's exit criteria and a 1-week shadow run before it serves riders.

## Rollback

| Trigger | Action | Time to act |
|---|---|---|
| Any guardrail broken, or a monitoring alert | **Kill switch:** a feature flag in the app hides the quote and shows "metered fare". The service keeps running in shadow. | Minutes, no deploy |
| A new model version misbehaves | Point `deployment.model_download` back to the previous release asset and its SHA-256 (see [ADR-0008](adr/0008-model-as-verified-release-asset.md)), redeploy | One config change |
| Service down | The app must treat `refused`, `no_quote` or a timeout (300 ms) as "metered fare" - an integration requirement; restart the process | Automatic fallback |

The kill switch is tested in Phase 1, before any rider depends on it.

## Owners

| Area | Owner |
|---|---|
| Model, retraining, monitoring | Data Science |
| Quote service, sizing, on-call | Software Engineering |
| A/B test design and readout | Product with Data Science |
| Wording of the quote in the app, regulatory review | Product with Compliance / Legal |
| Support ticket data for the guardrail | Customer Support |
| Go / no-go at each phase | Head of Operations (sponsor) |
