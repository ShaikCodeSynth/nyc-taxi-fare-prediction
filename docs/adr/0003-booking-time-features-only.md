# ADR-0003: Only booking-time features; no meter distance

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 01, enforced in Stage 06)

## Context
The quote is shown **before** the ride. The data also holds columns that only exist **after** it:
meter distance, dropoff time, duration, tolls, tip. The meter distance would be the strongest
input (correlation with the fare 0.966, against 0.940 for the straight-line distance), so a model
using it would look better offline and fail in production, where the value does not exist yet.

## Options
1. Use the meter distance - best offline score, impossible to serve. This is target leakage.
2. Predict the meter distance first, then the fare - two models, two error sources, and the first
   model still has only booking-time inputs.
3. **Use only what the booking app knows: coordinates, straight-line distance, time, airport flags.**

## Decision
14 booking-time features. Every column in the data is labelled in
`docs/business/data_requirements.md` as FEATURE, TARGET, CLEANING (find bad rows, never an input) or FORBIDDEN (known only after the ride).
Automated tests fail if a post-ride column reaches the model. Passenger count is available
but was dropped: it has no effect on the fare (Stage 05).

## Consequences
- The offline score is the score the product will see: no leakage gap.
- Accuracy is capped by what the booking moment cannot know - mainly traffic. This is why
  under-quotes (2.83% over $5) outnumber over-quotes (0.21%).
- The largest future gain is a better booking-time input: a routing service's driving distance
  and expected travel time.
