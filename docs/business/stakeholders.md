# Stakeholders

## 1. Stakeholder Map

| Stakeholder              | Role in the project            | What they need from it                         |
|--------------------------|--------------------------------|------------------------------------------------|
| Head of Operations       | Project sponsor, final approval| Fewer lost bookings, more revenue              |
| Product Manager (App)    | Owner of the booking app       | A reliable estimate to show in the app         |
| Customers (riders)       | See the estimate when booking  | A fair, accurate price before the ride         |
| Drivers                  | Affected by customer trust     | Fewer disputes about the final fare            |
| Customer Support         | Handles complaints             | Fewer "the price was different" complaints     |
| Finance                  | Tracks revenue impact          | Measurable gain from the estimate              |
| Data Engineering         | Provides and maintains data    | Clear data requirements                        |
| Software Engineering     | Integrates the model in the app| A documented, fast prediction API              |
| Data Science (this team) | Builds the model               | Clean data, clear targets, feedback            |
| Compliance / Legal       | Checks regulatory rules        | Estimate is clearly labelled, no personal data |

## 2. How the Prediction Will Be Used
1. Customer enters pickup and dropoff in the booking app.
2. The app sends the trip details to the prediction API.
3. The API returns an estimated fare in milliseconds.
4. The app shows the estimate (for example "Estimated fare: $14.50").
5. After the ride, the real fare is recorded and compared with the
   estimate (used for monitoring in Stage 10).

## 3. Approval Points
| Stage                         | Approved by                      |
|-------------------------------|----------------------------------|
| 01 Business Understanding     | Head of Operations, Product      |
| 04 Data Cleaning & Validation | Data Engineering                 |
| 08 Evaluation                 | Head of Operations, Product      |
| 09 Deployment                 | Software Engineering, Compliance |

## 4. Communication
- Short progress update at the end of every stage
- One PDF guide per stage in `docs/guides/`
- Final presentation of results to the sponsor (Stage 10)
