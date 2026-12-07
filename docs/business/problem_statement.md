# Problem Statement

## 1. Background
NYC yellow taxis charge a metered fare: the price is only known when the
ride ends. Ride-hailing apps show the price before the customer books.
Customers increasingly expect to know the price upfront, and a taxi
operator without an upfront estimate loses bookings to competitors.

## 2. Business Problem
The taxi operator wants to show customers an estimated fare at booking
time. If the estimate is too high, customers cancel and choose a
competitor (lost revenue). If it is too low, customers are surprised by
the final price (complaints, lost trust).

## 3. Objective
Build a model that predicts the metered fare (`fare_amount`) of a yellow
taxi trip **before the trip starts**, accurately enough to be shown to
customers as an upfront estimate.

## 4. Prediction Moment
The prediction is made **at booking time**. Only information available at
that moment may be used:

| Available at booking          | Not available (only known after the ride) |
|-------------------------------|-------------------------------------------|
| Pickup date and time          | Dropoff time, trip duration               |
| Pickup location (lat/long)    | Measured trip distance (`trip_distance`)  |
| Dropoff location (lat/long)   | Route taken, traffic met on the way       |
| Number of passengers          | Payment type, tip, tolls, total amount    |

## 5. Target Variable
`fare_amount`: the time-and-distance fare calculated by the meter, in USD.

Why `fare_amount` and not `total_amount`:
- **Tips** are chosen by the customer after the ride.
- **Tolls** depend on the route the driver takes.
- **Surcharges and taxes** (MTA tax, improvement surcharge, night/rush
  extra) follow fixed rules and can be added on top of the estimate.

## 6. Problem Type
Supervised machine learning, **regression** (predicting a number).

## 7. Scope
**In scope**
- Yellow taxi trips in NYC, standard and airport fares
- Data: January 2015, January–March 2016 (47,248,845 trips, counted in Stage 02)
- A model, an evaluation report and a demo app (Streamlit) with an API

**Out of scope**
- Predicting tips, tolls or the total amount
- Route planning or traffic prediction
- Dynamic (surge) pricing
- Green taxis and ride-hailing (Uber/Lyft) trips

## 8. Data Split Strategy
Fares are predicted for the **future**, so data is split by time,
not randomly:
- **Train:** January–February 2016
- **Test:** March 2016 (unseen future month)
- **Drift check:** January 2015 (does the model still work on older data?)

## 9. Success Criteria
Defined in detail in `kpis_and_metrics.md`. In short: the estimate must be
within ±$2.50 of the real fare for at least 80% of trips, and the model
must clearly beat a simple baseline.

## 10. Deliverables
1. Cleaned, validated dataset and data quality report
2. Exploratory analysis with business insights
3. Trained, evaluated and explained model
4. Fare-estimator app and prediction API
5. Final report and one PDF guide per stage
