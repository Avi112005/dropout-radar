# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `FATAL Flags parsing error: Unknown command line flag ' ...'` from `bq query` | SQL starting with `--` comments passed as an argument | Pipe the file on stdin: `bq query --use_legacy_sql=false < file.sql` |
| `bq` works in a terminal but the profiler says it is missing (Windows) | `bq` is `bq.cmd` | The scripts look for both; otherwise run from Cloud Shell |
| `python3` opens the Microsoft Store (Windows) | Store alias | Use `python`, or disable the alias in *App execution aliases* |
| ROC AUC ≈ 0.99 | Target leakage (a feature measured after the outcome) | Rebuild features from data before the prediction moment only |
| ROC AUC ≈ 0.5 | No signal, or label inverted / mostly NULL | Check `label_rate` in the profile and the `train_filter` |
| Coded integer treated as a number by BQML | INT64 code not cast | Add it to `categorical` in the spec |
| `write mode is 'blocked', only SELECT statements are allowed` | Write attempted through a read-only source | Expected for read tools; the write tool must use the action source |
| Write tool returns `REJECTED: ... cooldown` during testing | Duplicate within `cooldown_days` | Use another entity, or delete your `smoke-test` rows |
| `Model not found` when scoring | Training not finished / different dataset | Wait for `CREATE MODEL` to finish; check `model_name` and `dataset` |
| Training takes 10-15 min on ~10k rows | Boosted trees + global explain | Normal; run it in the background |
