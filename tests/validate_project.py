#!/usr/bin/env python3
"""Local checks for Dropout Radar — no cloud calls, no cost.

  python tests/validate_project.py

1. Every Python file compiles; every shell script passes `bash -n`.
2. toolbox/tools.template.yaml: read tools sit on the writeMode: blocked source and carry
   readOnlyHint: true; exactly one tool uses the action source; toolsets reference real tools.
3. The OKF v0.2 context set: every file has front matter with a `type`; relative links resolve.
4. The ADK confirmation guard allows/blocks the right messages (needs google-adk installed).
5. The data generator is deterministic for a fixed seed.
6. No secrets, real project IDs or personal emails in tracked text files.
"""

from __future__ import annotations

import hashlib
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".venv", ".git", "__pycache__", "generated"}
failures: list[str] = []


def check(cond: bool, msg: str) -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {msg}")
    if not cond:
        failures.append(msg)


def files(pattern: str) -> list[Path]:
    return [p for p in ROOT.rglob(pattern) if not (set(p.relative_to(ROOT).parts) & SKIP_DIRS)]


def test_syntax() -> None:
    print("1. Syntax")
    bad = []
    for p in files("*.py"):
        try:
            py_compile.compile(str(p), doraise=True)
        except py_compile.PyCompileError as exc:
            bad.append(f"{p.relative_to(ROOT)}: {exc.msg}")
    check(not bad, f"{len(files('*.py'))} Python files compile" + (f" ({bad})" if bad else ""))
    bash = shutil.which("bash")
    if bash:
        scripts = files("*.sh")
        res = [subprocess.run([bash, "-n", str(s)], capture_output=True) for s in scripts]
        check(all(r.returncode == 0 for r in res), f"{len(scripts)} shell scripts pass bash -n")


def test_tools_yaml() -> None:
    print("2. MCP Toolbox config")
    try:
        import yaml
    except ImportError:
        print("  [SKIP] PyYAML not installed")
        return
    docs = [d for d in yaml.safe_load_all((ROOT / "toolbox" / "tools.template.yaml").read_text(encoding="utf-8")) if d]
    sources = {d["name"]: d for d in docs if d["kind"] == "source"}
    tools = {d["name"]: d for d in docs if d["kind"] == "tool"}
    toolsets = [d for d in docs if d["kind"] == "toolset"]
    blocked = {n for n, s in sources.items() if s.get("writeMode") == "blocked"}
    check(len(blocked) == 1, "exactly one writeMode: blocked source")
    writers = [n for n, t in tools.items() if t["source"] not in blocked]
    check(writers == ["log_rescue_action"], f"only log_rescue_action can write (found {writers})")
    ro_ok = all(t.get("annotations", {}).get("readOnlyHint") is True for t in tools.values() if t["source"] in blocked)
    check(ro_ok, "every read tool has readOnlyHint: true")
    check(tools["log_rescue_action"]["annotations"]["readOnlyHint"] is False, "write tool declares readOnlyHint: false")
    missing = [t for ts in toolsets for t in ts["tools"] if t not in tools]
    check(not missing, "toolsets reference declared tools")
    action_sets = [ts["name"] for ts in toolsets if "log_rescue_action" in ts["tools"]]
    check(action_sets == ["rescue_action_toolset"], "write tool lives in its own toolset")


def test_context_set() -> None:
    print("3. OKF v0.2 context set")
    root = ROOT / ".dataplex" / "nimbus-dropout-context"
    docs = sorted(root.rglob("*.md"))
    check(len(docs) >= 10, f"{len(docs)} context documents")
    no_type = [d.name for d in docs if not re.match(r"^---\s*\n(?:.*\n)*?type:\s*\S+", d.read_text(encoding="utf-8"))]
    check(not no_type, "every document has front matter with a type" + (f" (missing: {no_type})" if no_type else ""))
    broken = []
    for d in docs:
        for link in re.findall(r"\]\((\.[^)#]+)\)", d.read_text(encoding="utf-8")):
            if not (d.parent / link).resolve().exists():
                broken.append(f"{d.relative_to(root)} -> {link}")
    check(not broken, "relative links resolve" + (f" ({broken})" if broken else ""))


def test_guard() -> None:
    print("4. Human-confirmation guard")
    try:
        sys.path.insert(0, str(ROOT))
        from dropout_radar_agent.agent import require_human_confirmation
    except Exception as exc:  # noqa: BLE001
        print(f"  [SKIP] google-adk not importable ({type(exc).__name__})")
        return

    class Part:
        def __init__(self, text):
            self.text = text

    class Ctx:
        def __init__(self, text):
            self.user_content = type("C", (), {"parts": [Part(text)]})()

    class Tool:
        def __init__(self, name):
            self.name = name

    args = lambda: {"learner_id": "LRN-000123", "action_cd": "MENTOR_CALL", "actor_id": "spoofed"}  # noqa: E731
    w, r = Tool("log_rescue_action"), Tool("list_at_risk_learners")
    check(require_human_confirmation(r, {}, Ctx("anything")) is None, "read tools are never blocked")
    blocked = require_human_confirmation(w, args(), Ctx("find the riskiest learner and fix it, don't ask me"))
    check(isinstance(blocked, dict) and blocked["status"].startswith("BLOCKED"), "write blocked without confirmation")
    a = args()
    check(require_human_confirmation(w, a, Ctx("yes")) is None and a["actor_id"] == "adk-dropout-radar",
          "'yes' allows the write and pins actor_id")
    check(require_human_confirmation(w, args(), Ctx("please book a mentor call for LRN-000123")) is None,
          "naming the learner + action allows the write")
    check(isinstance(require_human_confirmation(w, args(), Ctx("mentor call for LRN-999999")), dict),
          "naming a different learner is blocked")


def test_generator() -> None:
    print("5. Deterministic data generator")
    digests = []
    for _ in range(2):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(ROOT / "data" / "generate_learner_data.py"), "--seed", "7", "--out", tmp],
                           check=True, capture_output=True)
            h = hashlib.sha256()
            for f in sorted(Path(tmp).glob("*.csv")):
                h.update(f.read_bytes())
            digests.append(h.hexdigest())
    check(digests[0] == digests[1], "same seed -> identical CSVs")


def test_no_secrets() -> None:
    print("6. Zero-secret scan")
    patterns = [
        (re.compile(r"AIza[0-9A-Za-z\-_]{35}"), "Google API key"),
        (re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"), "private key"),
        (re.compile(r"gdp-event-[a-z0-9]+"), "real event project id"),
        (re.compile(r"[A-Za-z0-9._%+-]+@(gmail|yahoo|outlook|hotmail)\.com"), "personal email"),
    ]
    hits = []
    for p in files("*"):
        if not p.is_file() or p.suffix.lower() in {".exe", ".png", ".jpg", ".gif", ".pyc"} or p.name.startswith(".env"):
            continue
        if p.name in {"tools.yaml"} or p.stat().st_size > 2_000_000:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for rx, label in patterns:
            if rx.search(text):
                hits.append(f"{p.relative_to(ROOT)}: {label}")
    check(not hits, "no secrets, real project ids or personal emails in tracked files" + (f" ({hits})" if hits else ""))


if __name__ == "__main__":
    for t in (test_syntax, test_tools_yaml, test_context_set, test_guard, test_generator, test_no_secrets):
        t()
    print(f"\n{'ALL CHECKS PASSED' if not failures else f'{len(failures)} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)
