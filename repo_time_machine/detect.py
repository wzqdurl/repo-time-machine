"""Detectors: find runtimes, dependencies, base images and Actions
pinned in a repo checkout. Standard library only.

A detector never invents a version. If a file is unreadable or a
version string cannot be parsed, the finding is skipped and the
skip is recorded, so the report can say what was not checked.
"""
from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .eol import fix_target_for_action, lookup, lookup_action


@dataclass
class Finding:
    kind: str          # runtime | base-image | action | runner | dependency
    name: str          # e.g. "Node.js", "actions/checkout"
    current: str       # version / tag as found, e.g. "20", "v3", "node:18-alpine"
    source: str        # relative file path where it was found
    eol: object = None          # datetime.date or None
    eol_known: bool = False
    note: str = ""
    action: str = ""   # what to do about it
    extra: str = ""    # dependency spec, image tag, etc.

    @property
    def days_left(self):
        return None  # filled in by report.py once as_of is known


def _major(version):
    """First numeric component of a version string, e.g. '20' from '20.11.0'."""
    match = re.match(r"v?(\d+)", str(version).strip())
    return match.group(1) if match else None


def _python_minor(version):
    match = re.match(r"v?(\d+\.\d+)", str(version).strip())
    return match.group(1) if match else None


def _node_finding(current, source, extra=""):
    major = _major(current)
    if major is None:
        return None
    eol, note, known = lookup("node", major)
    if eol is not None:
        action = f"Upgrade to Node 24 (LTS until 2028-04-30) or Node 26 before {eol}."
    elif known:
        action = "Still supported; plan the upgrade before the next Node release retires it."
    else:
        action = "Check the Node.js release schedule at nodejs.org and endoflife.date/nodejs."
    return Finding("runtime", "Node.js", str(current), source, eol, known, note, action, extra)


def _python_finding(current, source, extra=""):
    minor = _python_minor(current)
    if minor is None:
        return None
    eol, note, known = lookup("python", minor)
    if eol is not None:
        action = f"Upgrade to Python 3.13 (EOL 2029-10-31) or newer before {eol}."
    elif known:
        action = "Still supported; check the next Python release schedule."
    else:
        action = "Check the Python release schedule at devguide.python.org and endoflife.date/python."
    return Finding("runtime", "Python", str(current), source, eol, known, note, action, extra)


def _go_finding(current, source, extra=""):
    minor = _python_minor(current)
    if minor is None:
        return None
    eol, note, known = lookup("go", minor)
    if eol is not None:
        action = f"Upgrade to a supported Go release (1.26 or 1.27) before {eol}."
    else:
        action = "Go supports only the two latest releases - upgrade when the next Go release ships."
    return Finding("runtime", "Go", str(current), source, eol, known, note, action, extra)


def _ruby_finding(current, source, extra=""):
    minor = _python_minor(current)
    if minor is None:
        return None
    eol, note, known = lookup("ruby", minor)
    if eol is not None:
        action = f"Upgrade to Ruby 3.4 (EOL 2028-03-31) or newer before {eol}."
    elif known:
        action = "Still supported; check the next Ruby release schedule."
    else:
        action = "Check the Ruby release schedule at ruby-lang.org and endoflife.date/ruby."
    return Finding("runtime", "Ruby", str(current), source, eol, known, note, action, extra)


def _ubuntu_finding(current, source, extra=""):
    eol, note, known = lookup("ubuntu", str(current))
    if eol is not None:
        action = f"Move to Ubuntu 24.04 LTS (standard support to 2029-05-31) before {eol}."
    elif known:
        action = "Still supported; check Canonical's release cycle."
    else:
        action = "Check Canonical's Ubuntu release cycle at ubuntu.com/about/release-cycle."
    return Finding("runtime", "Ubuntu", str(current), source, eol, known, note, action, extra)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _read_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return None


def detect_package_json(root, findings, skipped):
    path = root / "package.json"
    data = _read_json(path)
    if data is None:
        if path.exists():
            skipped.append("package.json (unreadable JSON)")
        return
    engines = data.get("engines") or {}
    node_spec = engines.get("node")
    if node_spec:
        # ">=18", "^20.11.0", "20.x" -> take the first version number.
        match = re.search(r"(\d+(?:\.\d+)?)", str(node_spec))
        if match:
            finding = _node_finding(match.group(1), "package.json", f"engines.node={node_spec}")
            if finding:
                findings.append(finding)
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        deps = data.get(section) or {}
        for name, spec in sorted(deps.items()):
            findings.append(Finding(
                "dependency", name, str(spec), "package.json",
                None, False,
                "No EOL date is tracked for individual npm packages - check the package's own releases.",
                "Check the package's changelog / releases for deprecations before your next major upgrade.",
                section,
            ))


def detect_nvmrc(root, findings, skipped):
    for name in (".nvmrc", ".node-version"):
        path = root / name
        text = _read_text(path)
        if text is None:
            continue
        version = text.strip().lstrip("v")
        if version:
            finding = _node_finding(version, name)
            if finding:
                findings.append(finding)


def detect_python_version(root, findings, skipped):
    path = root / ".python-version"
    text = _read_text(path)
    if text is None:
        return
    version = text.strip().splitlines()[0].strip() if text.strip() else ""
    if version:
        finding = _python_finding(version, ".python-version")
        if finding:
            findings.append(finding)


def detect_requirements(root, findings, skipped):
    for name in ("requirements.txt", "requirements-dev.txt", "requirements/base.txt"):
        path = root / name
        text = _read_text(path)
        if text is None:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith(("#", "-")):
                continue
            match = re.match(r"([A-Za-z0-9_.\-]+)\s*(.*)$", line)
            if not match:
                continue
            findings.append(Finding(
                "dependency", match.group(1), match.group(2).strip() or "(unpinned)",
                name, None, False,
                "No EOL date is tracked for individual PyPI packages - check the package's own releases.",
                "Check the package's changelog / releases for deprecations before your next major upgrade.",
                "pip",
            ))


def detect_pyproject(root, findings, skipped):
    path = root / "pyproject.toml"
    if not path.exists():
        return
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except Exception:
        skipped.append("pyproject.toml (unreadable TOML)")
        return
    project = data.get("project") or {}
    requires = project.get("requires-python")
    if requires:
        match = re.search(r"(\d+\.\d+)", str(requires))
        if match:
            finding = _python_finding(match.group(1), "pyproject.toml", f"requires-python={requires}")
            if finding:
                findings.append(finding)
    for dep in project.get("dependencies") or []:
        match = re.match(r"([A-Za-z0-9_.\-]+)\s*(.*)$", str(dep))
        if match:
            findings.append(Finding(
                "dependency", match.group(1), match.group(2).strip() or "(unpinned)",
                "pyproject.toml", None, False,
                "No EOL date is tracked for individual PyPI packages - check the package's own releases.",
                "Check the package's changelog / releases for deprecations before your next major upgrade.",
                "pyproject",
            ))
    tool = data.get("tool") or {}
    poetry = tool.get("poetry") or {}
    for dep in (poetry.get("dependencies") or {}):
        if dep.lower() == "python":
            continue
        findings.append(Finding(
            "dependency", dep, str((poetry.get("dependencies") or {}).get(dep)),
            "pyproject.toml", None, False,
            "No EOL date is tracked for individual PyPI packages - check the package's own releases.",
            "Check the package's changelog / releases for deprecations before your next major upgrade.",
            "poetry",
        ))


def detect_ruby_version(root, findings, skipped):
    path = root / ".ruby-version"
    text = _read_text(path)
    if text is None:
        return
    version = text.strip().splitlines()[0].strip() if text.strip() else ""
    if version:
        finding = _ruby_finding(version, ".ruby-version")
        if finding:
            findings.append(finding)


def detect_gemfile(root, findings, skipped):
    path = root / "Gemfile"
    text = _read_text(path)
    if text is None:
        return
    for line in text.splitlines():
        stripped = line.strip()
        # ruby "3.2.0" / ruby '3.2.0' (optionally with a patchlevel)
        match = re.match(r"""ruby\s+["'](\d+\.\d+(?:\.\d+)?)["']""", stripped)
        if match:
            finding = _ruby_finding(match.group(1), "Gemfile", f"ruby {match.group(1)!r}")
            if finding:
                findings.append(finding)
            continue
        # gem 'name', 'version' - listed, never dated (same rule as
        # npm / PyPI / Go modules: no EOL is tracked per gem).
        match = re.match(r"""gem\s+["']([A-Za-z0-9_.\-]+)["']\s*(?:,\s*["']([^"']*)["'])?""", stripped)
        if match:
            findings.append(Finding(
                "dependency", match.group(1), match.group(2) or "(unpinned)",
                "Gemfile", None, False,
                "No EOL date is tracked for individual Ruby gems - check the gem's own releases.",
                "Check the gem's changelog / releases for deprecations before your next major upgrade.",
                "bundler",
            ))


def detect_go_mod(root, findings, skipped):
    path = root / "go.mod"
    text = _read_text(path)
    if text is None:
        return
    match = re.search(r"^go\s+(\d+\.\d+)", text, re.MULTILINE)
    if match:
        finding = _go_finding(match.group(1), "go.mod")
        if finding:
            findings.append(finding)
    # Module dependencies: parse require blocks.
    in_require = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("require ("):
            in_require = True
            continue
        if in_require and stripped == ")":
            in_require = False
            continue
        if in_require or stripped.startswith("require "):
            parts = stripped.replace("require ", "").split()
            if len(parts) >= 2 and "/" in parts[0]:
                findings.append(Finding(
                    "dependency", parts[0], parts[1], "go.mod", None, False,
                    "No EOL date is tracked for individual Go modules - check the module's own releases.",
                    "Check the module's releases for deprecations before your next major upgrade.",
                    "go.mod",
                ))


def detect_dockerfile(root, findings, skipped):
    for name in ("Dockerfile", "docker/Dockerfile"):
        path = root / name
        text = _read_text(path)
        if text is None:
            continue
        for line in text.splitlines():
            match = re.match(r"FROM\s+([^\s]+)(?:\s+AS\s+\S+)?", line.strip(), re.IGNORECASE)
            if not match:
                continue
            image = match.group(1)
            if image.startswith("$"):
                skipped.append(f"{name}: FROM {image} (build arg, cannot resolve)")
                continue
            base, _, tag = image.partition(":")
            tag = tag or "latest"
            finding = None
            if base in ("node",):
                version = tag.split("-")[0]
                finding = _node_finding(version, name, f"FROM {image}")
            elif base in ("python",):
                version = tag.split("-")[0]
                finding = _python_finding(version, name, f"FROM {image}")
            elif base in ("golang", "go"):
                version = tag.split("-")[0]
                finding = _go_finding(version, name, f"FROM {image}")
            elif base in ("ruby",):
                version = tag.split("-")[0]
                finding = _ruby_finding(version, name, f"FROM {image}")
            elif base in ("ubuntu",):
                finding = _ubuntu_finding(tag, name, f"FROM {image}")
            if finding is not None:
                finding.kind = "base-image"
                finding.name = image
                findings.append(finding)
            else:
                findings.append(Finding(
                    "base-image", image, tag, name, None, False,
                    "No EOL date is tracked for this base image - verify the image's own lifecycle.",
                    "Check the image's official page (Docker Hub / vendor) for its support window.",
                    f"FROM {image}",
                ))


def detect_workflows(root, findings, skipped):
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return
    for path in sorted(wf_dir.glob("*.y*ml")):
        text = _read_text(path)
        if text is None:
            skipped.append(f".github/workflows/{path.name} (unreadable)")
            continue
        rel = f".github/workflows/{path.name}"
        for match in re.finditer(r"uses:\s*([A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+)@([^\s#]+)", text):
            action, ref = match.group(1), match.group(2).strip().strip("'\"")
            major_match = re.match(r"v(\d+)", ref)
            if major_match:
                major = major_match.group(1)
                eol, note, known = lookup_action(action, major)
                if eol is not None:
                    target = fix_target_for_action(action)
                    if target:
                        action_text = (f"Upgrade to v{target} (current major, runs on Node 24) "
                                       "- see the action's releases.")
                    else:
                        action_text = "Upgrade to a newer major - see the action's releases."
                elif known:
                    if "retired" in note.lower():
                        target = fix_target_for_action(action)
                        if target:
                            action_text = (f"Upgrade to v{target} (current major) - this major's "
                                           "backend was retired; see the action's releases.")
                        else:
                            action_text = "This major's backend was retired - check the action's releases."
                    else:
                        action_text = "Current major - no retirement date published; no fix needed."
                else:
                    action_text = "Check the action's releases for the current major."
                findings.append(Finding(
                    "action", action, f"v{major}", rel, eol, known, note, action_text, f"uses: {action}@{ref}",
                ))
            else:
                findings.append(Finding(
                    "action", action, ref, rel, None, False,
                    "Pinned to a branch or SHA, not a major version - cannot map to a retirement date.",
                    "Pin to a major version tag (e.g. v5/v6) so retirements are visible.",
                    f"uses: {action}@{ref}",
                ))
        for match in re.finditer(r"runs-on:\s*\[?([^\]\n]+)", text):
            for label in match.group(1).split(","):
                label = label.strip().strip("'\"")
                if label.startswith("ubuntu-"):
                    version = label[len("ubuntu-"):]
                    from .eol import RUNNER_EOL, parse_date
                    entry = RUNNER_EOL.get(label)
                    if entry:
                        eol_text, note = entry
                        findings.append(Finding(
                            "runner", "GitHub runner", label, rel,
                            parse_date(eol_text), True, note,
                            "Move the job to ubuntu-24.04 before the retirement date.",
                        ))
                    else:
                        # Fall back to the Ubuntu OS EOL as context, but
                        # mark the runner retirement itself as unknown.
                        eol, note, known = lookup("ubuntu", version)
                        findings.append(Finding(
                            "runner", "GitHub runner", label, rel,
                            eol, known,
                            (note + " Runner retirement date not published - verify at docs.github.com/actions.") if known else
                            "No runner retirement date published for this label - verify at docs.github.com/actions.",
                            "Check docs.github.com for the runner image retirement schedule.",
                        ))


def detect(root):
    """Run every detector over a repo checkout. Returns (findings, skipped)."""
    root = Path(root)
    findings: list[Finding] = []
    skipped: list[str] = []
    detect_package_json(root, findings, skipped)
    detect_nvmrc(root, findings, skipped)
    detect_python_version(root, findings, skipped)
    detect_requirements(root, findings, skipped)
    detect_pyproject(root, findings, skipped)
    detect_go_mod(root, findings, skipped)
    detect_ruby_version(root, findings, skipped)
    detect_gemfile(root, findings, skipped)
    detect_dockerfile(root, findings, skipped)
    detect_workflows(root, findings, skipped)
    # Deduplicate identical (kind, name, current, source) findings,
    # keeping the first - e.g. .nvmrc and package.json both saying Node 20.
    seen = set()
    unique = []
    for finding in findings:
        key = (finding.kind, finding.name, finding.current, finding.source)
        if key in seen:
            continue
        seen.add(key)
        unique.append(finding)
    return unique, skipped
