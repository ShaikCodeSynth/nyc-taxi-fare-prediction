# Data sample - 2,000 test-month trips

[`test_month_sample.csv`](test_month_sample.csv) is a **fixed random sample** (seed 42) of
2,000 cleaned trips from the unseen test month (March 2016), with the model's quote for each.
It is here to show what the data and the results look like; the full data (3.3 GB of Parquet)
is not in the repository - see the [setup](../../README.md#-setup) to rebuild it.

Built by `scripts/build_data_sample.py` from the Stage 08 test predictions.

| Column | Meaning |
|--------|---------|
| `pickup_date`, `hour` | Pickup date and hour (local New York time) |
| `day_of_week` | 1 = Monday ... 7 = Sunday |
| `pickup_latitude` ... `dropoff_longitude` | Pickup and dropoff coordinates (rounded to 5 decimals, about 1 m) |
| `straight_miles` | Straight-line distance - known at booking time (the meter distance is not) |
| `trip_group` | `normal`, `JFK`, `LGA` (LaGuardia) or `EWR` (Newark), from the airport flags |
| `meter_fare` | The real metered fare in USD (the target) |
| `quote_lightgbm` | The selected model's upfront quote |
| `quote_baseline` | The simple baseline: $4.13 + $3.92 per straight-line mile |
| `quote_error` | `quote_lightgbm - meter_fare` (positive = quoted too high) |

On this sample the model's mean absolute error is $1.13 and 90.2% of quotes are within ±$2.50,
in line with the full test month ($1.19 and 89.5% on 11.8 million trips).

Source: [NYC Taxi & Limousine Commission trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) (public data).
