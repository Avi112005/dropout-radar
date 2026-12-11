-- Dropout Radar: weekly signup forecast per track (BigQuery ML ARIMA_PLUS)
-- and seat-fill outlook for UPCOMING cohorts.

CREATE OR REPLACE MODEL `{{PROJECT_ID}}.{{BQ_DATASET}}.signup_forecast_model`
OPTIONS (
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'week_start',
  time_series_data_col = 'signups',
  time_series_id_col = 'track',
  data_frequency = 'WEEKLY',
  horizon = 12,
  auto_arima = TRUE,
  clean_spikes_and_dips = TRUE
) AS
SELECT track, TIMESTAMP(week_start) AS week_start, signups
FROM `{{PROJECT_ID}}.{{BQ_DATASET}}.v_weekly_signups`;

CREATE OR REPLACE TABLE `{{PROJECT_ID}}.{{BQ_DATASET}}.signup_forecast`
OPTIONS (description = '12-week signup forecast per track with 90% prediction interval.')
AS
SELECT
  track,
  DATE(forecast_timestamp) AS week_start,
  ROUND(GREATEST(forecast_value, 0), 1) AS forecast_signups,
  ROUND(GREATEST(prediction_interval_lower_bound, 0), 1) AS lower_90,
  ROUND(prediction_interval_upper_bound, 1) AS upper_90
FROM ML.FORECAST(
  MODEL `{{PROJECT_ID}}.{{BQ_DATASET}}.signup_forecast_model`,
  STRUCT(12 AS horizon, 0.9 AS confidence_level)
);
