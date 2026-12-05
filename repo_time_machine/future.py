"""--future-test: prove the fixed repo still works, in a disposable copy.

This is the v3 headline: a report says what *will* break; a fix
says what changed; --future-test shows the result actually works
afterwards, with real evidence, not a claim.

Safety rules — the point of this tool is trust, so the checks
themselves must be trustworthy:
  * Never executes repo code as a program: no bot.py, no server,
    no entrypoints, no `python <repo-file>`, no installs of any
    kind, no network.
  * Python files are only COMPILED (`python -m py_compile` parses
    the file; it never imports it and never runs it). JS files are
    only SYNTAX-CHECKED (`node --check` parses; it never runs).
  * The repo's own test suite is run ONLY when test files exist
    in the repo and the runner is already installed (pytest /
    unittest / npm test). It runs in the disposable copy, with a
    hard timeout, and its output is captured. If no suite exists,
    or the runner is not installed, that is reported plainly —
    never faked as a pass.
  * Everything runs with a timeout, in the target copy only.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

# Directories that are never scanned: VCS, caches, vendored code.
SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".tox",
    "dist", "build", ".eggs", "site-packages",
}
# Hard caps so a huge repo cannot make a check run forever.
MAX_FILES = 500
COMPILE_TIMEOUT = 30      # seconds, per file
SUITE_TIMEOUT = 120       # seconds, per test suite


def iter_code_files(root):
    """Yield (relative_path, kind) for .py / .js files in a repo.

    kind is "py" or "js". Skips SKIP_DIRS and anything over the cap;
    the cap count is reported by compile_check as `skipped`.
    """
    root = Path(root)
    found = []
    skipped = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix == ".py":
            kind = "py"
        elif path.suffix in (".js", ".mjs", ".cjs"):
            kind = "js"
        else:
            continue
        if len(found) >= MAX_FILES:
            skipped += 1
            continue
        found.append((str(path.relative_to(root)), kind))
    return found, skipped


def _run(cmd, timeout, cwd=None):
    """Run one command, capturing output. Never raises."""
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
        )
        return result.returncode, (result.stdout or "") + (result.stderr or "")
    except subprocess.TimeoutExpired:
        return None, f"TIMEOUT after {timeout}s: {' '.join(cmd)}"
    except Exception as exc:  # noqa: BLE001 - report, don't crash
        return None, f"could not run {' '.join(cmd)}: {exc}"


def _best_error_line(lines):
    """Pick the most informative error line.

    For py_compile the last line is the SyntaxError. For
    `node --check` the last line is the Node.js version banner
    ("Node.js v24.22.1"), so prefer the line naming the error.
    """
    if not lines:
        return "compile failed (no output)"
    for line in lines:
        if "SyntaxError" in line or "Error:" in line:
            return line.strip()
    return lines[-1].strip()


def compile_check(root):
    """Compile-check every .py / .js file. Returns a result dict.

    py_compile and node --check only parse; neither executes code.
    """
    files, skipped = iter_code_files(root)
    py_files = [rel for rel, kind in files if kind == "py"]
    js_files = [rel for rel, kind in files if kind == "js"]
    node = shutil.which("node")

    py_failed = []
    for rel in py_files:
        code, output = _run(
            [sys.executable, "-m", "py_compile", str(Path(root) / rel)],
            COMPILE_TIMEOUT,
        )
        if code != 0:
            lines = [ln for ln in output.splitlines() if ln.strip()]
            py_failed.append({
                "file": rel,
                "error": _best_error_line(lines),
            })
    js_failed = []
    if node:
        for rel in js_files:
            code, output = _run(
                [node, "--check", str(Path(root) / rel)], COMPILE_TIMEOUT,
            )
            if code != 0:
                lines = [ln for ln in output.splitlines() if ln.strip()]
                js_failed.append({
                    "file": rel,
                    "error": _best_error_line(lines),
                })

    return {
        "py": {
            "checked": len(py_files),
            "passed": len(py_files) - len(py_failed),
            "failed": py_failed,
        },
        "js": {
            "checked": len(js_files),
            "passed": len(js_files) - len(js_failed),
            "failed": js_failed,
            "node_available": bool(node),
        },
        "skipped": skipped,
    }


def _has_test_files(root):
    """True when the repo contains Python test files."""
    root = Path(root)
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        name = path.name
        if name.startswith("test_") and name.endswith(".py"):
            return True
        if name.endswith("_test.py"):
            return True
        if path.parent.name == "tests" and name.endswith(".py"):
            return True
    return False


def _pytest_available():
    code, _ = _run([sys.executable, "-m", "pytest", "--version"], 30)
    return code == 0


def _npm_test_declared(root):
    path = Path(root) / "package.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False
    scripts = data.get("scripts") or {}
    return bool(scripts.get("test"))


def detect_test_suites(root):
    """List the repo's test suites, runnable or not.

    Each entry: {"kind", "command", "runnable", "reason"}.
    A suite that exists but whose runner is missing is reported as
    not runnable — never silently skipped, never faked as a pass.
    """
    root = Path(root)
    suites = []
    if _has_test_files(root):
        if _pytest_available():
            suites.append({
                "kind": "pytest",
                "command": [sys.executable, "-m", "pytest", "-q"],
                "runnable": True,
                "reason": "test files found and pytest is installed",
            })
        else:
            suites.append({
                "kind": "pytest",
                "command": [sys.executable, "-m", "pytest", "-q"],
                "runnable": False,
                "reason": "test files found but pytest is not installed; "
                          "nothing was installed",
            })
            suites.append({
                "kind": "unittest",
                "command": [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                "runnable": True,
                "reason": "test files found; falling back to stdlib unittest "
                          "discovery (collects TestCase classes only)",
            })
    if _npm_test_declared(root):
        suites.append({
            "kind": "npm",
            "command": ["npm", "test"],
            "runnable": bool(shutil.which("node") and shutil.which("npm")),
            "reason": "package.json declares a test script"
                      if shutil.which("npm") else
                      "package.json declares a test script but npm is not installed",
        })
    return suites


def run_test_suite(root, suite, timeout=SUITE_TIMEOUT):
    """Run one detected suite in the copy. Returns a result dict."""
    if not suite["runnable"]:
        return {
            "kind": suite["kind"], "command": suite["command"],
            "ran": False, "passed": None, "returncode": None,
            "reason": suite["reason"], "output_tail": "",
        }
    code, output = _run(suite["command"], timeout, cwd=str(root))
    lines = [ln for ln in output.splitlines() if ln.strip()]
    return {
        "kind": suite["kind"], "command": suite["command"],
        "ran": True, "passed": code == 0, "returncode": code,
        "reason": suite["reason"],
        "output_tail": "\n".join(lines[-25:]),
    }


def future_test(root):
    """Run the full future check: compile + detected test suites."""
    compiled = compile_check(root)
    suites = detect_test_suites(root)
    results = [run_test_suite(root, suite) for suite in suites]
    return {
        "compile": compiled,
        "suites": results,
        "py_passed": compiled["py"]["passed"],
        "py_checked": compiled["py"]["checked"],
        "py_failed": compiled["py"]["failed"],
        "js_passed": compiled["js"]["passed"],
        "js_checked": compiled["js"]["checked"],
        "js_failed": compiled["js"]["failed"],
    }


def compare_future(before, after):
    """Before/after lines for a fix: compile counts that moved."""
    lines = []
    for label in ("py", "js"):
        b, a = before["compile"][label], after["compile"][label]
        lines.append(
            f"{label}: {b['passed']}/{b['checked']} compiled before -> "
            f"{a['passed']}/{a['checked']} compiled after"
        )
    return lines


def render_future_log(label, before, after, as_of):
    """Plain-text log of a future-test run (before/after or single)."""
    lines = []
    lines.append(f"Future-test - {label} (as of {as_of.isoformat()})")
    lines.append("")
    runs = [("Before fix", before)] if after is None else [
        ("Before fix", before), ("After fix", after)]
    if after is None:
        runs = [("Check", before)]
    for title, result in runs:
        compiled = result["compile"]
        lines.append(f"## {title}")
        lines.append("")
        lines.append(f"Python: {compiled['py']['passed']}/{compiled['py']['checked']} files compiled OK")
        for failure in compiled["py"]["failed"]:
            lines.append(f"  FAIL {failure['file']}: {failure['error']}")
        if compiled["js"]["node_available"]:
            lines.append(f"JavaScript: {compiled['js']['passed']}/{compiled['js']['checked']} files syntax-checked OK")
        else:
            lines.append("JavaScript: node not installed, 0 files checked")
        for failure in compiled["js"]["failed"]:
            lines.append(f"  FAIL {failure['file']}: {failure['error']}")
        if compiled["skipped"]:
            lines.append(f"Skipped {compiled['skipped']} code files (over the {MAX_FILES}-file cap)")
        lines.append("")
        if not result["suites"]:
            lines.append("Test suite: none found in this repo (no test files, no npm test script).")
        for suite in result["suites"]:
            if not suite["ran"]:
                lines.append(f"Test suite ({suite['kind']}): NOT RUN - {suite['reason']}")
            else:
                verdict = "PASSED" if suite["passed"] else "FAILED"
                lines.append(f"Test suite ({suite['kind']}): {verdict} "
                             f"(exit {suite['returncode']}) - {' '.join(suite['command'])}")
                if suite["output_tail"]:
                    lines.append("  --- last output ---")
                    for out_line in suite["output_tail"].splitlines():
                        lines.append(f"  {out_line}")
        lines.append("")
    if after is not None:
        lines.append("## Before -> after")
        lines.append("")
        for line in compare_future(before, after):
            lines.append(f"- {line}")
        lines.append("")
    lines.append("Method: Python files were only compiled (py_compile "
                 "parses, never imports or runs code); JS files were only "
                 "syntax-checked (node --check). Test suites run only when "
                 "test files exist and the runner is already installed; "
                 "nothing was installed and no entrypoint was executed.")
    lines.append("")
    return "\n".join(lines)
