# Data Requirements

## 1. Data Source
| Item        | Value                                                        |
|-------------|--------------------------------------------------------------|
| Publisher   | NYC Taxi & Limousine Commission (TLC), public open data      |
| Dataset     | Yellow Taxi Trip Records                                     |
| Files       | yellow_tripdata_2015-01.csv, 2016-01, 2016-02, 2016-03       |
| Size        | 4 files, 6.89 GB, 47,248,845 rows (counted in Stage 02)      |
| Granularity | One row = one completed taxi trip                            |
| Personal data | None (no names, card numbers or driver IDs)                |

## 2. Column Dictionary and Usage

Usage classes:
- **FEATURE**: known at booking time, may be used by the model
- **TARGET**: the value we predict
- **CLEANING**: used only to find bad records or to create segments, never as a model input
- **FORBIDDEN**: only known after the ride, must never be a model input (data leakage)

| #  | Column                  | Meaning                                                      | Usage     |
|----|-------------------------|--------------------------------------------------------------|-----------|
| 1  | VendorID                | Meter provider: 1 = Creative Mobile Technologies, 2 = VeriFone | CLEANING |
| 2  | tpep_pickup_datetime    | Date and time the meter was started                          | FEATURE   |
| 3  | tpep_dropoff_datetime   | Date and time the meter was stopped                          | CLEANING  |
| 4  | passenger_count         | Number of passengers (entered by the driver)                 | FEATURE   |
| 5  | trip_distance           | Distance driven in miles (measured by the meter)             | CLEANING  |
| 6  | pickup_longitude        | Pickup longitude                                             | FEATURE   |
| 7  | pickup_latitude         | Pickup latitude                                              | FEATURE   |
| 8  | RatecodeID              | Rate: 1 Standard, 2 JFK, 3 Newark, 4 Nassau/Westchester, 5 Negotiated, 6 Group ride | CLEANING |
| 9  | store_and_fwd_flag      | Y = trip stored in the meter before sending (no connection)  | CLEANING  |
| 10 | dropoff_longitude       | Dropoff longitude                                            | FEATURE   |
| 11 | dropoff_latitude        | Dropoff latitude                                             | FEATURE   |
| 12 | payment_type            | 1 Credit card, 2 Cash, 3 No charge, 4 Dispute, 5 Unknown, 6 Voided | CLEANING |
| 13 | fare_amount             | Time-and-distance fare from the meter (USD)                  | TARGET    |
| 14 | extra                   | Rush hour and overnight surcharges ($0.50 / $1)              | FORBIDDEN |
| 15 | mta_tax                 | $0.50 MTA tax                                                | FORBIDDEN |
| 16 | tip_amount              | Tip (credit card only; cash tips not recorded)               | FORBIDDEN |
| 17 | tolls_amount            | Tolls paid during the trip                                   | FORBIDDEN |
| 18 | improvement_surcharge   | $0.30 surcharge per trip                                     | FORBIDDEN |
| 19 | total_amount            | Total charged (excludes cash tips)                           | FORBIDDEN |

### Why some columns are CLEANING and not FEATURE
- **tpep_dropoff_datetime, trip_distance**: only known after the ride.
  Used to detect impossible trips (e.g. 0 minutes, 300 miles).
- **RatecodeID**: set by the driver during the trip. Airport trips are
  instead detected from the coordinates (a feature built in Stage 06).
- **payment_type**: used to remove "No charge", "Dispute" and "Voided" trips.
- **VendorID, store_and_fwd_flag**: technical fields, not known to the
  customer; used only for data quality checks.

## 3. Known Schema Difference
| File                        | Column name  |
|-----------------------------|--------------|
| yellow_tripdata_2015-01.csv | `RateCodeID` |
| yellow_tripdata_2016-0*.csv | `RatecodeID` |

Stage 02 (ingestion) must rename it to one standard name before combining files.

## 4. Data Quality Requirements (applied in Stage 04)
| Rule ID | Rule                                                                  |
|---------|-----------------------------------------------------------------------|
| DQ-01   | Pickup and dropoff coordinates inside the NYC area (lat 40.5–41.0, long -74.3 to -73.7) |
| DQ-02   | fare_amount between $2.50 (minimum fare) and $250                     |
| DQ-03   | passenger_count between 1 and 6                                       |
| DQ-04   | Dropoff time after pickup time; duration between 1 minute and 3 hours |
| DQ-05   | trip_distance greater than 0 and at most 100 miles                    |
| DQ-06   | payment_type not 3 (No charge), 4 (Dispute) or 6 (Voided)            |
| DQ-07   | Pickup date inside the file's month                                   |
| DQ-08   | No exact duplicate rows                                               |
| DQ-09   | RatecodeID one of 1, 2, 3, 4, 6 (removes 5 Negotiated and unknown codes such as 99) - added in Stage 04 after the Stage 03 findings |

All rules were measured on every row in Stage 03 (`docs/data_understanding_report.md`)
and approved for Stage 04 on 2026-12-07.

Rows that break a rule are not deleted: they are moved to
`data/quarantine/` with the rule ID, so every removal can be explained.

## 5. Data Requirements for Production (future data)
- From **July 2016** onward, TLC publishes pickup/dropoff as **taxi zone IDs**
  instead of coordinates. A production version would need coordinates from
  the booking app (the app knows them) or a zone-based model.
