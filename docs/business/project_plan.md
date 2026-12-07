# Project Plan

## 1. Methodology
The project follows **CRISP-DM** (Cross-Industry Standard Process for
Data Mining), the most widely used process for data science projects:

Business Understanding → Data Understanding → Data Preparation →
Modeling → Evaluation → Deployment

Each CRISP-DM phase maps to one or more project stages below. Work is done
one stage at a time; a stage starts only when the previous one is done.

## 2. Stages, Deliverables and Effort

| Stage | Name                        | CRISP-DM phase         | Main deliverables                                         | Effort  |
|-------|-----------------------------|------------------------|-----------------------------------------------------------|---------|
| 00    | Environment Setup           | (setup)                | ds_env, folder structure, config, logger, tests           | 1 day   |
| 01    | Business Understanding      | Business Understanding | 6 business documents, column check                        | 1 day   |
| 02    | Data Ingestion              | Data Understanding     | 4 CSV files → Parquet, standard column names, row counts  | 1 day   |
| 03    | Data Understanding          | Data Understanding     | Data profile, data dictionary check, quality findings     | 2 days  |
| 04    | Data Cleaning & Validation  | Data Preparation       | Rules DQ-01..08 applied, quarantine, quality report       | 2 days  |
| 05    | Exploratory Data Analysis   | Data Understanding     | Charts, business insights, target review                  | 2 days  |
| 06    | Feature Engineering         | Data Preparation       | Distance, time and airport features; train/test sets      | 2 days  |
| 07    | Modeling                    | Modeling               | Baseline + 3 models, tuning, saved best model             | 3 days  |
| 08    | Evaluation & Explainability | Evaluation             | KPI report by segment, SHAP explanations, drift check     | 2 days  |
| 09    | Deployment                  | Deployment             | Streamlit app, FastAPI endpoint, latency test             | 2 days  |
| 10    | Monitoring & Final Report   | Deployment             | Monitoring plan, final report, presentation               | 1 day   |
|       | **Total**                   |                        |                                                           | **19 days** |

Effort is an estimate of focused working days, not calendar dates.

## 3. Definition of Done (every stage)
A stage is done only when all of these are true:
- [ ] Code is in `src/nyc_taxi_fare/` (reusable) and `scripts/` (runner)
- [ ] Settings are in `configs/config.yaml`, nothing hard-coded
- [ ] Unit tests written and all passing
- [ ] Runner script executed successfully with a log in `logs/`
- [ ] Results reviewed (numbers checked, not just "it ran")
- [ ] README updated
- [ ] Numbered PDF guide created in `docs/guides/`

## 4. Milestones

| Milestone | After stage | Meaning                                                   |
|-----------|-------------|-----------------------------------------------------------|
| M1        | 01          | Problem, KPIs and data requirements agreed                |
| M2        | 04          | Clean, validated data ready                               |
| M3        | 06          | Model-ready train and test sets                           |
| M4        | 08          | Model meets (or clearly reports against) the KPI targets  |
| M5        | 10          | App, API and final report delivered                       |

## 5. Go / No-Go Decision (after Stage 08)
- **Go**: KPI targets met → deploy (Stage 09).
- **Go with limits**: targets met overall but not for some segments →
  deploy and show the estimate only where the model is reliable.
- **No-Go**: targets not met → return to Stage 06/07 with the findings,
  or revise targets with Product (documented, with reasons).

## 6. Document Index (Stage 01)

| Document                   | Content                                   |
|----------------------------|-------------------------------------------|
| problem_statement.md       | Problem, objective, target, scope         |
| stakeholders.md            | Who is involved and how the model is used |
| kpis_and_metrics.md        | Business KPIs, model metrics, targets     |
| data_requirements.md       | Columns, usage classes, quality rules     |
| assumptions_and_risks.md   | Assumptions, risk register, constraints   |
| project_plan.md            | Stages, deliverables, milestones          |
