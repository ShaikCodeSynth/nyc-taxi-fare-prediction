# Exploratory Data Analysis Report (Stage 05)

| Item | Value |
|---|---|
| Project | NYC Taxi Fare Prediction (upfront fare at booking time) |
| Stage | 05 - Exploratory Data Analysis (CRISP-DM phase 2, continued) |
| Data | `data/processed`, **training months only**: Jan + Feb 2016, **21,617,224 trips** |
| Held out | Mar 2016 (test) - not looked at; Jan 2015 used only for the drift question Q5 |
| Script | `scripts/run_stage_05_eda.py` (27 s) |
| Log | `logs/stage_05_eda.log` |
| Evidence | 8 tables `reports/tables/stage_05_*.csv`, 9 charts `reports/figures/stage_05_*.png` |
| Method | Every number is computed by DuckDB on the full training data; charts use a fixed random sample of 1,000,000 trips (seed 42) and only illustrate the tables |

The six questions were written in `configs/config.yaml` (`eda.questions`) **before** the
data was explored, each tied to a decision in a later stage.

---

## 1. Summary

| # | Question | Answer | Proposed decision |
|---|---|---|---|
| Q1 | Fare vs distance and duration | Almost linear: r = **0.967** with distance | Baseline model: linear fare on distance |
| Q2 | Hour and weekday | Hour matters a lot (traffic); weekday a little | Features: hour, weekday, rush-hour flag |
| Q3 | Airport trips | Separate group; JFK = flat **$52** | Features: airport flags |
| Q4 | Passenger count | **No effect** on the price | Drop the feature |
| Q5 | Drift Jan 2015 vs Jan 2016 | Small (+2.3% fare per mile) | Keep the planned drift check |
| Q6 | Bias from cleaning (risk R-1) | Even by hour; **Vendor 1 lost 2.6x more** to GPS errors | Document as a known limitation |

---

## 2. Q1 - Fare vs distance and duration

Charts: `stage_05_01_fare_distribution.png`, `stage_05_02_fare_vs_distance.png` ·
Tables: `stage_05_fare_by_distance.csv`, `stage_05_fare_correlations.csv`

| Measure | Value |
|---|---|
| Correlation fare - distance | **0.967** |
| Correlation fare - duration | 0.881 |
| Linear fit (least squares) | fare = **$4.48 + $2.71 per mile** |
| Median fare | $9.00 |

| Distance | Share of trips | Median fare | Fare per mile |
|---|---:|---:|---:|
| 0-1 mi | 26.2% | $5.50 | $7.50 |
| 1-2 mi | 33.0% | $8.00 | $5.59 |
| 2-3 mi | 15.4% | $11.50 | $4.63 |
| 3-5 mi | 11.9% | $15.50 | $4.02 |
| 5-10 mi | 8.4% | $23.50 | $3.37 |
| 10-20 mi | 4.7% | $42.50 | $2.98 |
| 20-100 mi | 0.5% | $52.00 | $2.53 |

**Findings**

1. Distance explains most of the fare. This matches the 2016 meter: a fixed start fee plus a
   price per distance.
2. The price per mile **falls** with distance, because the fixed start fee is spread over more
   miles. A straight line is a good baseline, but not the final model.
3. The fare distribution is right-skewed (median $9.00, long tail), with a spike at $52.

**Important for Stage 06:** `trip_distance` is the **meter** distance, known only after the
trip. It is a cleaning column, not a feature (Stage 01). At booking time the distance must be
computed from the pickup and dropoff coordinates, for example the straight-line
(haversine) distance.

**Decision D-1:** the Stage 07 baseline is a linear fare on the **coordinate distance**,
fitted on the training data.

---

## 3. Q2 - Hour of day and day of week

Charts: `stage_05_03_fare_per_mile_by_hour.png`, `stage_05_04_trips_and_fare_by_weekday.png` ·
Table: `stage_05_fare_by_time.csv`

| | Weekday (Mon-Fri) | Weekend (Sat-Sun) |
|---|---|---|
| Lowest fare per mile | $3.81 at 4:00 | $3.77 at 5:00 |
| Highest fare per mile | **$6.28 at 9:00** | $5.38 at 19:00 |
| Median speed range | 8.2 - 17.9 mph | 10.1 - 18.2 mph |

| Weekday | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---:|---:|---:|---:|---:|---:|---:|
| Trips (millions) | 2.92 | 2.83 | 2.95 | 3.10 | **3.56** | 3.28 | 2.97 |
| Median fare | $8.90 | $9.27 | $9.28 | $9.33 | $9.27 | $9.16 | $9.05 |
| Fare per mile | $5.23 | $5.60 | $5.60 | $5.58 | $5.44 | $5.14 | $4.84 |

**Findings**

1. **The hour matters a lot.** On weekdays one mile costs **65% more at 9:00 than at 4:00**
   ($6.28 vs $3.81). The cause is traffic: the meter also charges for time spent slow or waiting,
   and the median speed drops from 17.9 to 8.2 mph.
2. The weekday pattern differs from the weekend pattern: weekdays have a morning rush peak,
   weekends do not.
3. The weekday changes **how many** trips there are (Friday is busiest) more than the price. The
   median fare only moves between $8.90 and $9.33, but the fare per mile is lower on Sundays.

**Decision D-2:** time features are pickup **hour**, **day of week**, and a weekday/weekend
flag. The model can learn the hour x weekday combination, so no hand-made rush-hour flag is
needed. A flag can be added if Stage 08 shows errors at rush hour.

---

## 4. Q3 - Airport trips

Charts: `stage_05_05_airport_fares.png`, `stage_05_09_pickup_density_map.png` ·
Table: `stage_05_airport_trips.csv`

| Airport | Direction | Trips | Median fare | Exactly $52 | Median distance |
|---|---|---:|---:|---:|---:|
| JFK | starts here | 444,754 | **$52.00** | 57.7% | 17.6 mi |
| JFK | ends here | 166,898 | **$52.00** | 84.3% | 17.3 mi |
| LaGuardia | starts here | 517,944 | $30.50 | 0.2% | 9.7 mi |
| LaGuardia | ends here | 240,336 | $31.00 | 0.2% | 10.0 mi |
| Newark | starts here | 37 | $40.50 | 2.7% | 12.4 mi |
| Newark | ends here | 30,092 | $67.00 | 0.3% | 17.5 mi |
| Not an airport | - | ~20.7M | $9.00 | 0.8% | 1.6 mi |

**Findings**

1. **JFK is a flat-rate airport:** most JFK trips cost exactly $52, the flat fare between JFK and
   Manhattan. The price depends on **where** the trip goes, not on the distance. A distance-only
   model gets this wrong: the linear fit predicts about $52 only near 17.6 miles.
2. LaGuardia is metered (almost no $52 fares) and costs about $30 for 10 miles.
3. Newark (New Jersey) drop-offs cost more ($67). Newark pickups are very rare (37), because
   NYC yellow taxis seldom pick up in New Jersey.
4. The airport boxes in `config.yaml` match the dense pickup areas on the map (chart 09).

**Decision D-3:** location features are flags **pickup at JFK / LGA / EWR** and **dropoff at JFK
/ LGA / EWR**, from the airport boxes. The raw coordinates stay features too, for other places,
such as Manhattan versus the outer boroughs.

---

## 5. Q4 - Passenger count

Chart: `stage_05_06_fare_by_passenger_count.png` · Table: `stage_05_fare_by_passengers.csv`

| Passengers | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| Share of trips | 71.0% | 14.3% | 4.0% | 1.9% | 5.5% | 3.4% |
| Median fare | $9.00 | $9.50 | $9.50 | $9.50 | $9.00 | $9.00 |
| Fare per mile | $5.36 | $5.26 | $5.29 | $5.26 | $5.25 | $5.29 |

**Finding:** the meter charges the same for 1 to 6 passengers. The fare per mile varies by only
$0.12, and the small differences in median fare come from slightly different trip distances.

**Decision D-4:** **drop `passenger_count`** as a feature. It adds no information about the
price, and every unused input is one less thing the booking app must send. Stage 08 can confirm
this with feature importance if it is kept for comparison.

---

## 6. Q5 - Drift: January 2015 vs January 2016

Chart: `stage_05_07_drift_2015_vs_2016.png` · Table: `stage_05_drift_compare.csv`

| Measure | Jan 2015 | Jan 2016 | Change |
|---|---:|---:|---:|
| Clean trips | 12,332,504 | 10,577,913 | -14.2% |
| Mean fare | $11.79 | $12.33 | +4.6% |
| Median fare | $9.00 | $9.00 | 0 |
| Median distance | 1.70 mi | 1.70 mi | 0 |
| Median duration | 10.0 min | 10.5 min | +5.0% |
| Median fare per mile | $5.19 | $5.31 | +2.3% |
| Median speed | 11.1 mph | 10.6 mph | -3.9% |

**Findings**

1. Prices are almost the same in both years (no fare change between the two years; assumption
   A-02). Trips became slightly **slower**, so slightly more expensive per mile.
2. There are 14% fewer yellow-taxi trips in Jan 2016, probably because ride-hailing apps took
   part of the market. That affects demand, not the price per trip.

**Decision D-5:** keep the planned drift check (Stage 08: MAE on Jan 2015 must be within +20% of
the March 2016 test MAE). Expect a small, but measurable, difference.

---

## 7. Q6 - Bias from cleaning (risk R-1)

Chart: `stage_05_08_quarantine_share_by_hour.png` ·
Tables: `stage_05_quarantine_by_hour.csv`, `stage_05_quarantine_by_vendor.csv`

| Group | Quarantined (all rules) | Removed for GPS (DQ-01) |
|---|---:|---:|
| Hours of the day | 2.55% (8:00) - 5.23% (4:00) | 1.63% - 2.09% |
| Vendor 1 | **4.25%** | **2.62%** |
| Vendor 2 | 1.93% | 1.01% |

**Findings**

1. **By hour:** GPS errors are spread evenly over the day (1.6%-2.1%), so removing them does
   not distort the time patterns of Q2. The all-rules share is higher at night (5.2% at 4:00),
   mostly short or odd night trips caught by the duration and distance rules.
2. **By vendor:** Vendor 1's devices produce **2.6 times more** GPS errors. The clean data
   therefore slightly **under-represents Vendor 1** (logged as warning EDA-101).
3. Vendor is not a model feature, and the vendor does not set the price (the meter rules are the
   same), so the impact on the model is expected to be **low**.

**Decision D-6:** record this as a known limitation in the model documentation (Stage 08/10).
No change to the cleaning rules.

---

## 8. Decisions that need your approval before Stage 06

| ID | Decision | Effect |
|---|---|---|
| D-1 | Baseline = linear fare on the **coordinate (haversine) distance** | Stage 07 baseline |
| D-2 | Time features: hour, day of week, weekend flag | Stage 06 |
| D-3 | Location features: 6 airport flags (pickup/dropoff × JFK/LGA/EWR), plus the 4 coordinates | Stage 06 |
| D-4 | **Drop `passenger_count`** | One feature fewer |
| D-5 | Keep the drift check as planned | Stage 08 |
| D-6 | Vendor 1 bias: document only | Stage 08/10 |

Planned booking-time feature set (if all approved):

| Group | Features |
|---|---|
| Location | pickup_latitude, pickup_longitude, dropoff_latitude, dropoff_longitude |
| Distance | haversine distance (computed from the coordinates) |
| Time | hour, day_of_week, is_weekend |
| Airports | pickup_jfk, pickup_lga, pickup_ewr, dropoff_jfk, dropoff_lga, dropoff_ewr |

No column from the cleaning or forbidden classes (Stage 01) is used; `trip_distance`,
dropoff time and all amounts other than the target stay out of the model.

**Decision (2026-12-07):** D-1 to D-6 approved as written. The feature set is recorded in
`configs/config.yaml` (`features` section, status `approved`); Stage 06 reads it from there.

---

## 9. Limitations of this analysis

- Medians per hour x weekday cell are combined by trip-weighted averaging in charts 03 and 04,
  an approximation of the true median. Exact per-cell values are in `stage_05_fare_by_time.csv`.
- The airport boxes are rectangles. They include a little of the area around each airport.
- Only two winter months are explored. Seasonal effects (summer, holidays) cannot be seen.
