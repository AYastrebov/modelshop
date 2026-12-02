"""What a run verified: collected while the script runs, summarised when it ends.

Every export, check() and claim is recorded here. At exit the run prints one
summary, compares it with the previous run, and writes out/report.json, which
the publish gate reads.
"""
from __future__ import annotations

import atexit
import json
import sys
import time
from typing import Any

from ._core import OUT, _event

REPORT = OUT / "report.json"
_state: dict[str, Any] = {"exports": [], "checks": [], "claims": [], "armed": False, "crashed": False}


def _arm() -> None:
    if _state["armed"]:
        return
    _state["armed"] = True
    atexit.register(_finish)
    previous_hook = sys.excepthook

    def hook(kind, value, traceback):
        _state["crashed"] = True
        previous_hook(kind, value, traceback)

    sys.excepthook = hook


def record_export(name: str, problems: list[str]) -> None:
    _arm()
    _state["exports"].append({"name": name, "problems": problems})


def record_check(name: str, warnings: list[dict[str, Any]], stale: list[str]) -> None:
    _arm()
    _state["checks"].append({"name": name, "warnings": warnings, "stale_accepts": stale})


def record_claim(claim_id: str, ok: bool, value: Any, expected: str, detail: str = "") -> None:
    """One verified statement about the geometry. Prints its own line."""
    _arm()
    _state["claims"].append({"id": claim_id, "ok": bool(ok), "value": value,
                             "expected": expected, "detail": detail})
    shown = "" if value is None or isinstance(value, dict) else f": {value}"
    print(f"[claim] {'ok  ' if ok else 'FAIL'} {claim_id}{shown}"
          + (f" (expected {expected})" if expected else "") + (f"; {detail}" if detail else ""))


def _numbers(value: Any) -> dict[str, float]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return {"": float(value)}
    if isinstance(value, dict):
        return {str(k): float(v) for k, v in value.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)}
    return {}


def _compare(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[str]:
    """What moved since the previous run: the part of a green run that still deserves a look."""
    old = {c["id"]: c for c in before}
    lines = []
    for claim in after:
        prior = old.pop(claim["id"], None)
        if prior is None:
            continue
        if prior["ok"] and not claim["ok"]:
            lines.append(f"REGRESSED {claim['id']}: was {prior['value']}, now {claim['value']}")
        elif not prior["ok"] and claim["ok"]:
            lines.append(f"fixed {claim['id']}: {prior['value']} -> {claim['value']}")
        else:
            was, now = _numbers(prior["value"]), _numbers(claim["value"])
            moved = [f"{key + ' ' if key else ''}{was[key]:g} -> {now[key]:g}"
                     for key in now if key in was and abs(was[key] - now[key]) > 0.011]
            if moved:
                lines.append(f"drifted {claim['id']}: " + ", ".join(moved))
    lines += [f"no longer checked: {claim_id}" for claim_id in old]
    return lines


def _finish() -> None:
    exports, checks, claims = _state["exports"], _state["checks"], _state["claims"]
    if not (exports or checks or claims):
        return
    previous: dict[str, Any] = {}
    try:
        previous = json.loads(REPORT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass

    failed = [c for c in claims if not c["ok"]]
    open_warnings = [(c["name"], w) for c in checks for w in c["warnings"] if not w.get("accepted")]
    accepted = sum(1 for c in checks for w in c["warnings"] if w.get("accepted"))
    export_problems = [(e["name"], p) for e in exports for p in e["problems"]]
    stale = [(c["name"], code) for c in checks for code in c["stale_accepts"]]
    unchecked = sorted({e["name"] for e in exports} - {c["name"] for c in checks})
    nothing = bool(exports) and not checks and not claims

    print(f"[summary] {len(exports)} exports, {len(checks)} parts checked, {len(claims)} claims: "
          f"{len(claims) - len(failed)} pass, {len(failed)} FAIL; {len(open_warnings)} open warnings"
          + (f", {accepted} accepted" if accepted else ""))
    for claim in failed:
        print(f"          FAIL {claim['id']}: {claim['value']} (expected {claim['expected']})")
    for name, warning in open_warnings:
        print(f"          warning [{warning['code']}] {name}: {warning['message']}")
    for name, problem in export_problems:
        print(f"          export {name}: {problem}")
    for name, code in stale:
        print(f"          {name}: accept['{code}'] is no longer needed, remove it")
    for line in _compare(previous.get("claims", []), claims):
        print(f"          since the last run: {line}")
    if nothing:
        print("          NOTHING WAS CHECKED: this run exported models without check(), fit() or any claim. "
              "A clean exit says the script ran, not that the part is right.")
    elif unchecked and checks:
        print(f"          exported without check(): {', '.join(unchecked)}")
    if _state["crashed"]:
        print("          the script stopped on an error: this summary is incomplete")

    report = {
        "time": time.time(),
        "crashed": _state["crashed"],
        "exports": exports, "checks": checks, "claims": claims,
        "counts": {"exports": len(exports), "checked": len(checks), "claims": len(claims),
                   "failed": len(failed), "open_warnings": len(open_warnings) + len(export_problems),
                   "accepted": accepted, "unchecked": unchecked},
    }
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    except OSError:
        pass
    _event("summary", **report["counts"], crashed=_state["crashed"])
