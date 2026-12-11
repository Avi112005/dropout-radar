#!/usr/bin/env python3
"""Renders toolbox/tools.template.yaml into toolbox/tools.yaml.

Only non-secret identifiers are substituted ({{PROJECT_ID}}, {{BQ_DATASET}},
{{BQ_LOCATION}}). BigQuery uses Application Default Credentials, so no secret
ever lands in the rendered file.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, val = (part.strip() for part in line.split("=", 1))
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        os.environ.setdefault(key, val)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", default=str(ROOT / "toolbox" / "tools.template.yaml"))
    parser.add_argument("--output", default=str(ROOT / "toolbox" / "tools.yaml"))
    args = parser.parse_args()

    load_dotenv()
    project = os.environ.get("PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    if not project or project == "your-gcp-project-id":
        sys.exit("Set PROJECT_ID in .env (copy .env.example) before rendering tools.yaml.")

    subs = {
        "{{PROJECT_ID}}": project,
        "{{BQ_DATASET}}": os.environ.get("BQ_DATASET", "dropout_radar_ds"),
        "{{BQ_LOCATION}}": os.environ.get("BQ_LOCATION", "US"),
    }
    text = Path(args.template).read_text(encoding="utf-8")
    for token, value in subs.items():
        text = text.replace(token, value)
    if "{{" in text:
        sys.exit("Unrendered placeholder left in tools.yaml — check tools.template.yaml.")
    Path(args.output).write_text(text, encoding="utf-8")
    print(f"[OK] Rendered {args.output} (project={project}, dataset={subs['{{BQ_DATASET}}']})")


if __name__ == "__main__":
    main()
