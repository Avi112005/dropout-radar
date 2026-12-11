# Dropout Radar lab — troubleshooting

| Stage | Symptom | Fix |
|---|---|---|
| 1 | `Your active project does not match the quota project in your local ADC` | Run `gcloud auth application-default set-quota-project $PROJECT_ID` (the script tries this). |
| 1 | `Reauthentication failed` / ADC missing | `gcloud auth application-default login` |
| 2 | `Python was not found; run without arguments to install from the Microsoft Store` | Windows alias. The scripts fall back to `python`; or create `.venv` (`python -m venv .venv`). |
| 2 | `FATAL Flags parsing error` from `bq query` | SQL with leading `--` comments must be piped on stdin (the scripts already do this). |
| 3 | Training seems stuck | BOOSTED_TREE + global explain takes 10-15 min on ~10k rows. Check `bq ls -j`. |
| 5 | App says `Cannot reach MCP Toolbox` | Start Toolbox first (`infra/04_run_local.sh`), or check port 5000 is free. |
| 5 | `404 Publisher model ... not found` | The model name is not enabled in your project/region. Set `GEMINI_MODEL` in `.env` to one that responds (e.g. `gemini-3.5-flash`) and keep `GOOGLE_CLOUD_LOCATION=global`. |
| 5 | `429 RESOURCE_EXHAUSTED` | Gemini quota burst. Wait a minute; `grounding_eval.py` retries with backoff. |
| 5 | Replies take 20-60 s | Gemini latency varies by model. `gemini-3.5-flash` with `GEMINI_THINKING_LEVEL=low` is the fastest in testing. |
| 6 | Rescue says `BLOCKED_AWAITING_CONFIRMATION` | Working as intended — reply "yes" to confirm the proposed learner and action. |
| 6 | `REJECTED: same action already logged ... 7 days` | Policy rule 2. Pick another action or learner. |
| 7 | Grounded score below 8/8 on a rerun | LLM output varies slightly; rerun, then read the SQL in the report to see which rule it missed. |
