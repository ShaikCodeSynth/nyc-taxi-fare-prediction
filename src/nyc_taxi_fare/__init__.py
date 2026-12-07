"""
nyc_taxi_fare
=============
Predict NYC taxi fares before the ride starts.

Subpackages are added stage by stage:
    utils       - logging and shared helpers   (Stage 00)
    ingestion   - CSV to Parquet               (Stage 02)
    validation  - data quality rules           (Stage 04)
    cleaning    - cleaning steps               (Stage 04)
    analysis    - EDA                          (Stage 05)
    features    - feature engineering          (Stage 06)
    modeling    - model training               (Stage 07)
    evaluation  - metrics and SHAP             (Stage 08)
    serving     - app and API helpers          (Stage 09)
"""

__version__ = "0.1.0"
