#!/usr/bin/env python3
"""Generates the Nimbus Academy learner dataset for Dropout Radar.

Nimbus Academy is a fictional online school that runs 8-week, cohort-based
tech courses (AI Engineering, Data Analytics, Web Development, Cloud Ops) with
two live sessions and one graded assignment per week.

The generator is zero-dependency (standard library only) and deterministic
(--seed). It deliberately seeds real-world data hazards so the BigQuery ML,
grounding, and agent layers have something real to catch:

  * Coded / cryptic columns: plan_cd, acq_src_id, employment_stat,
    delivery_mode_cd, attended_flg ('R' = watched the recording), late_flg
    ('X' = excused extension, NOT late).
  * ~4% missing age_band, ~5% ungraded (NULL) assignment scores,
    ~6% NULL csat_score.
  * ~0.5% watch_minutes telemetry glitches (9999) and a few negative
    resolution_hours on tickets.
  * Class imbalance: ~29% of learners in completed cohorts drop out
    (free-audit learners ~48%).

Cohort lifecycle is computed against --as-of (default 2026-12-11):
  COMPLETED  -> all 8 weeks generated, dropped_out label known (0/1)
  ACTIVE     -> only finished weeks generated, dropped_out is NULL (unknown)
  UPCOMING   -> learners have signed up, no activity yet

Usage:
  python data/generate_learner_data.py --seed 42 --as-of 2026-12-11
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

TRACKS = {
    # track: (first cohort start, difficulty logit, base seats)
    "AI_ENG": (date(2025, 2, 3), 0.25, 150),
    "DATA_AN": (date(2025, 2, 10), 0.0, 130),
    "WEB_DEV": (date(2025, 2, 17), 0.05, 120),
    "CLOUD_OPS": (date(2025, 2, 24), 0.12, 100),
}
COHORT_CADENCE_DAYS = 28
COURSE_WEEKS = 8
SESSIONS_PER_WEEK = 2
EARLY_WARNING_WEEKS = 3  # documented in the churn charter

REGIONS = ["IN-NORTH", "IN-SOUTH", "IN-WEST", "IN-EAST", "INTL"]
REGION_W = [0.24, 0.30, 0.22, 0.12, 0.12]
AGE_BANDS = ["18-22", "23-27", "28-35", "36+"]
AGE_W = [0.30, 0.34, 0.26, 0.10]

# plan_cd: 1 = Paid upfront, 2 = EMI installments, 3 = Scholarship, 4 = Free audit
PLAN_W = {1: 0.34, 2: 0.30, 3: 0.12, 4: 0.24}
PLAN_LOGIT = {1: -0.35, 2: 0.25, 3: -0.30, 4: 1.15}
# acq_src_id: 11 YouTube organic, 12 LinkedIn ad, 13 referral, 14 college partner, 15 webinar
ACQ_W = {11: 0.32, 12: 0.20, 13: 0.14, 14: 0.16, 15: 0.18}
ACQ_LOGIT = {11: 0.0, 12: 0.15, 13: -0.45, 14: 0.10, 15: 0.35}
# employment_stat: STU student, EMP employed, JOB job-seeker, SLF self-employed
EMP_W = {"STU": 0.36, "EMP": 0.38, "JOB": 0.18, "SLF": 0.08}
EMP_LOGIT = {"STU": 0.0, "EMP": 0.40, "JOB": -0.25, "SLF": 0.20}
# delivery_mode_cd: 1 weekday-evening live, 2 weekend live, 3 self-paced + weekly live
DELIVERY_LOGIT = {1: 0.0, 2: -0.10, 3: 0.50}
EXP_LOGIT = {0: 0.55, 1: 0.20, 2: 0.0, 3: -0.25}

TICKET_CATEGORIES = [
    "Payment",
    "Technical",
    "Content_Difficulty",
    "Schedule_Conflict",
    "Mentor",
    "Refund_Request",
]


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def weighted(rng: random.Random, weights: dict):
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]


def build_cohorts(as_of: date) -> list[dict]:
    cohorts = []
    horizon = as_of + timedelta(days=60)  # include ~2 upcoming cohorts per track
    for track, (first_start, _difficulty, seats) in TRACKS.items():
        start = first_start
        n = 1
        while start <= horizon:
            end = start + timedelta(days=COURSE_WEEKS * 7 - 1)
            if end < as_of:
                status = "COMPLETED"
            elif start <= as_of:
                status = "ACTIVE"
            else:
                status = "UPCOMING"
            delivery_mode_cd = 3 if n % 5 == 0 else (2 if n % 3 == 0 else 1)
            cohorts.append(
                {
                    "cohort_id": f"{track}-{start:%y%m%d}",
                    "track": track,
                    "start_date": start,
                    "end_date": end,
                    "delivery_mode_cd": delivery_mode_cd,
                    "mentor_id": f"MNT-{(list(TRACKS).index(track) * 5 + n) % 18 + 1:02d}",
                    "seats": seats,
                    "status": status,
                }
            )
            start += timedelta(days=COHORT_CADENCE_DAYS)
            n += 1
    return cohorts


def weeks_completed(cohort: dict, as_of: date) -> int:
    if cohort["status"] == "COMPLETED":
        return COURSE_WEEKS
    if cohort["status"] == "UPCOMING":
        return 0
    return max(0, min(COURSE_WEEKS, (as_of - cohort["start_date"]).days // 7))


def generate(seed: int, as_of: date, out_dir: Path) -> dict[str, int]:
    rng = random.Random(seed)
    cohorts = build_cohorts(as_of)

    learners, attendance, submissions, tickets = [], [], [], []
    learner_seq = ticket_seq = 0

    for cohort in cohorts:
        track = cohort["track"]
        difficulty = TRACKS[track][1]
        # Seasonal demand: busier Jan-Mar and Jul-Aug, plus gentle growth over time.
        month = cohort["start_date"].month
        season = 1.18 if month in (1, 2, 3) else (1.10 if month in (7, 8) else 0.92)
        growth = 1.0 + 0.012 * ((cohort["start_date"] - date(2025, 1, 1)).days / 30)
        fill = min(1.0, rng.uniform(0.62, 0.86) * season * growth)
        n_learners = int(cohort["seats"] * fill)
        wk_done = weeks_completed(cohort, as_of)

        for _ in range(n_learners):
            learner_seq += 1
            lid = f"LRN-{learner_seq:06d}"
            plan_cd = weighted(rng, PLAN_W)
            acq_src_id = weighted(rng, ACQ_W)
            employment_stat = weighted(rng, EMP_W)
            prior_exp_lvl = rng.choices([0, 1, 2, 3], weights=[0.28, 0.34, 0.26, 0.12])[0]
            lead_days = int(rng.triangular(3, 70, 18))
            signup_date = cohort["start_date"] - timedelta(days=lead_days)
            if cohort["status"] == "UPCOMING" and signup_date > as_of:
                continue  # has not signed up yet
            age_band = rng.choices(AGE_BANDS, weights=AGE_W)[0]
            if rng.random() < 0.04:
                age_band = ""  # NULL hazard
            region = rng.choices(REGIONS, weights=REGION_W)[0]
            email_opt_in = 1 if rng.random() < 0.71 else 0

            logit = (
                -1.85
                + difficulty
                + PLAN_LOGIT[plan_cd]
                + ACQ_LOGIT[acq_src_id]
                + EMP_LOGIT[employment_stat]
                + EXP_LOGIT[prior_exp_lvl]
                + DELIVERY_LOGIT[cohort["delivery_mode_cd"]]
                + (0.25 if lead_days > 40 else 0.0)
                + rng.gauss(0, 0.45)
            )
            will_drop = rng.random() < sigmoid(logit)
            drop_week = rng.choices([2, 3, 4, 5, 6], weights=[0.18, 0.26, 0.26, 0.18, 0.12])[0] if will_drop else 99

            # Personal engagement baseline
            base_att = min(0.97, max(0.35, rng.gauss(0.86, 0.08)))
            rec_pref = 0.45 if employment_stat in ("EMP", "SLF") else 0.12  # watches recordings instead of live
            skill = rng.gauss(74 + 4 * prior_exp_lvl, 9)

            for week in range(1, wk_done + 1):
                if week >= drop_week:
                    engage = 0.0
                elif will_drop and week >= drop_week - 2:
                    engage = base_att * (0.55 if week == drop_week - 1 else 0.78)
                else:
                    engage = base_att
                for s in range(SESSIONS_PER_WEEK):
                    session_date = cohort["start_date"] + timedelta(days=(week - 1) * 7 + (0 if s == 0 else 3))
                    if rng.random() < engage:
                        flg = "R" if rng.random() < rec_pref else "Y"
                        minutes = int(rng.gauss(52 if flg == "Y" else 38, 12))
                    else:
                        flg = "N"
                        minutes = 0 if rng.random() < 0.85 else int(rng.uniform(1, 9))
                    if flg != "N" and rng.random() < 0.005:
                        minutes = 9999  # telemetry glitch hazard
                    attendance.append(
                        {
                            "attendance_id": f"ATT-{len(attendance) + 1:07d}",
                            "learner_id": lid,
                            "cohort_id": cohort["cohort_id"],
                            "week_no": week,
                            "session_date": session_date.isoformat(),
                            "attended_flg": flg,
                            "watch_minutes": max(0, minutes),
                        }
                    )

                submit_p = engage * (0.93 if plan_cd != 4 else 0.62)
                if rng.random() < submit_p:
                    due = datetime.combine(
                        cohort["start_date"] + timedelta(days=(week - 1) * 7 + 6), datetime.min.time()
                    ) + timedelta(hours=23, minutes=59)
                    late_roll = rng.random()
                    late_p = 0.28 if employment_stat == "EMP" else 0.14
                    if will_drop and week >= drop_week - 2:
                        late_p += 0.2
                    if late_roll < 0.04:
                        late_flg, offset_h = "X", rng.uniform(12, 72)  # excused extension
                    elif late_roll < 0.04 + late_p:
                        late_flg, offset_h = "Y", rng.uniform(2, 96)
                    else:
                        late_flg, offset_h = "N", -rng.uniform(1, 120)
                    decline = 8 if (will_drop and week >= drop_week - 2) else 0
                    score = max(0.0, min(100.0, rng.gauss(skill - decline - (4 if will_drop else 0), 10)))
                    score_out = "" if rng.random() < 0.05 else f"{score:.1f}"
                    submissions.append(
                        {
                            "submission_id": f"SUB-{len(submissions) + 1:07d}",
                            "learner_id": lid,
                            "cohort_id": cohort["cohort_id"],
                            "week_no": week,
                            "due_ts": due.strftime("%Y-%m-%d %H:%M:%S"),
                            "submitted_ts": (due + timedelta(hours=offset_h)).strftime("%Y-%m-%d %H:%M:%S"),
                            "score": score_out,
                            "late_flg": late_flg,
                        }
                    )

            # Support tickets during the cohort (or before start for upcoming)
            active_days = wk_done * 7 if wk_done else max(1, (as_of - signup_date).days)
            ticket_rate = 0.22 + (0.35 if will_drop else 0.0) + (0.15 if plan_cd == 2 else 0.0)
            n_tickets = sum(1 for _ in range(3) if rng.random() < ticket_rate / 2)
            for _ in range(n_tickets):
                ticket_seq += 1
                weights = [0.12, 0.22, 0.20, 0.20, 0.10, 0.04]
                if plan_cd == 2:
                    weights[0] += 0.25
                if will_drop:
                    weights[2] += 0.20
                    weights[5] += 0.08
                if employment_stat == "EMP":
                    weights[3] += 0.15
                cat = rng.choices(TICKET_CATEGORIES, weights=weights)[0]
                created = (cohort["start_date"] if wk_done else signup_date) + timedelta(
                    days=rng.randint(0, max(0, active_days - 1))
                )
                if created > as_of:
                    created = as_of
                res_h = round(rng.expovariate(1 / 20), 1)
                if rng.random() < 0.01:
                    res_h = -res_h  # clock-skew hazard
                csat = "" if rng.random() < 0.06 else str(max(1, min(5, round(rng.gauss(3.4 if will_drop else 4.1, 0.9)))))
                tickets.append(
                    {
                        "ticket_id": f"TKT-{ticket_seq:06d}",
                        "learner_id": lid,
                        "created_date": created.isoformat(),
                        "issue_category": cat,
                        "resolution_hours": res_h,
                        "csat_score": csat,
                    }
                )

            if cohort["status"] == "COMPLETED":
                dropped_out = "1" if will_drop else "0"
            else:
                dropped_out = ""  # unknown until the cohort finishes

            learners.append(
                {
                    "learner_id": lid,
                    "cohort_id": cohort["cohort_id"],
                    "signup_date": signup_date.isoformat(),
                    "region": region,
                    "age_band": age_band,
                    "plan_cd": plan_cd,
                    "acq_src_id": acq_src_id,
                    "employment_stat": employment_stat,
                    "prior_exp_lvl": prior_exp_lvl,
                    "email_opt_in": email_opt_in,
                    "dropped_out": dropped_out,
                }
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    cohort_rows = [
        {
            **c,
            "start_date": c["start_date"].isoformat(),
            "end_date": c["end_date"].isoformat(),
            "weeks_completed": weeks_completed(c, as_of),
        }
        for c in cohorts
    ]
    tables = {
        "cohorts": cohort_rows,
        "learners": learners,
        "session_attendance": attendance,
        "assignment_submissions": submissions,
        "support_tickets": tickets,
    }
    for name, rows in tables.items():
        with (out_dir / f"{name}.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    return {name: len(rows) for name, rows in tables.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--as-of", default="2026-12-11", help="Snapshot date (YYYY-MM-DD)")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "generated"))
    args = parser.parse_args()
    counts = generate(args.seed, date.fromisoformat(args.as_of), Path(args.out))
    for name, n in counts.items():
        print(f"  {name:<24} {n:>8,} rows")


if __name__ == "__main__":
    main()
