# Evidence: `gcp-bqml-risk-rescue` end to end on real data

The new skill was run against the live Dropout Radar feature view on 2026-12-11, exactly as
its SKILL.md describes. Nothing in the output below was hand-edited except the project id.

## 1. Profile (`scripts/profile_table.py`)
```
# Profile: <PROJECT_ID>.dropout_radar_ds.v_learner_features  (9,991 rows, 9,496 labeled)
- Label positive rate 28.6%: use AUTO_CLASS_WEIGHTS = TRUE (imbalanced).
- Undocumented coded columns - ground them before letting an agent query them
  (gcp-knowledge-grounding skill): cohort_status, delivery_mode_cd, plan_cd, acq_src_id,
  employment_stat, prior_exp_lvl
```

## 2. Render (`scripts/render_risk_kit.py --spec examples/nimbus_dropout.spec.json`)
Six files: training SQL, evaluation SQL, scoring SQL with Shapley drivers, ledger DDL,
`tools.yaml`, and a README with the run order. The official `gcp-adk-mcp-data-agent` validator:
```
Audited risk_kit/tools.yaml: 2 source(s), 5 tool(s), 2 toolset(s).
[PASS] MCP Toolbox configuration passed all schema & least-privilege checks!
```

## 3. Train + evaluate (the kit's own model, held-out cohorts from 2026-06 onward)
| precision | recall | accuracy | F1 | log loss | ROC AUC |
|---|---|---|---|---|---|
| 0.722 | 0.722 | 0.838 | 0.722 | 0.398 | **0.876** |

Top global drivers: missed_sessions_w1_3 (0.339), avg_score_w1_3 (0.191), engagement_trend
(0.178), submissions_w1_3 (0.153), plan_cd (0.121). Same story as the hand-built model (0.883).

## 4. Score
`HIGH 110 · MEDIUM 99 · LOW 286` (scoring dry run: 7.6 MB).

## 5. The generated gated write tool, invoked directly with MCP Toolbox v1.19.0
```
MENTOR_CALL for a free-audit learner  -> REJECTED: MENTOR_CALL is only for plan_cd in (1, 2, 3)
PAYMENT_PLAN_REVIEW for a scholarship -> REJECTED: PAYMENT_PLAN_REVIEW is only for plan_cd in (2)
PEER_BUDDY for an EMI learner         -> LOGGED
same PEER_BUDDY again                 -> REJECTED: same action already logged in the last 7 days
```
The kit's test model, tables and ledger rows were deleted after this run.
