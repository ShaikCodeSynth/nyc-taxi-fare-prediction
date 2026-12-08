# ADR-0004: LightGBM with Huber loss as the production model

- **Status:** Accepted
- **Date:** 2026-12-07 (Stage 07)

## Context
The relationship between distance, place, time and fare is non-linear (airport flat fares, rush
hours). The training set has 18.9 million trips. A few fares are extreme but valid (long
waits in traffic), and squared-error loss gives them large weight. The primary metric, fixed in
Stage 01, is MAE.

## Options compared on the validation week

| Model | Validation MAE | Within ±$2.50 | Over-quote > $5 | Train time | Targets met |
|---|--:|--:|--:|--:|--:|
| Linear baseline on distance | $2.07 | 75.3% | 1.69% | 0.4 s | 3 / 7 |
| LightGBM, squared error | $1.24 | 89.3% | 0.54% | 48 min | 7 / 7 |
| **LightGBM, Huber loss** | **$1.17** | **89.7%** | **0.21%** | 81 min | **7 / 7** |

Also considered and dropped:
- **LightGBM, absolute-error loss** - stopped after about 11 minutes on a 2M-trip sample with no
  result (squared error took 87 s), because LightGBM re-fits every leaf as a median.
- **Neural networks** - no expected gain on 14 tabular features, much slower to train on a CPU,
  and harder to explain.

## Decision
LightGBM with Huber loss (alpha 0.9): errors above $0.90 count linearly, so extreme fares pull
less. Chosen by the rule fixed before training: lowest validation MAE.

## Consequences
- Lowest MAE and 2.6x fewer large over-quotes than squared error.
- Training ran to the 10,000-tree cap while still improving by about $0.0005 per 250 trees.
  Accepted: the remaining gain is under $0.01.
- 10,000 trees make a 235 MB model file and a 340 MB process. Quotes still take 28.5 ms (p95),
  well under the 100 ms target. If memory becomes a cost problem, a higher learning rate with
  fewer trees is the first lever to test.
