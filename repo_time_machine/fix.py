"""--fix: actually apply the upgrades repo-time-machine reports.

Rules, by design:
  * Only dated findings that already broke or break within 365 days
    are fixed (expired / high / soon). Anything with no known EOL
    date is left untouched - never guessed, never changed.
  * Only the files the detectors read are ever written:
    package.json, .nvmrc, .node-version, .python-version,
    pyproject.toml, Dockerfile, and .github/workflows/*.yml.
    .git is never touched, no git command is ever run, nothing is
    pushed and no PR is opened.
  * --dry-run prints the exact unified diff that would be applied
    and writes nothing. --fix writes the files, prints the diff
    that was applied, and re-runs the scan to show before/after.
  * Fix targets are the verified current majors in eol.py
    (checkout/setup-node/setup-python/setup-go -> v7, cache -> v6,
    upload-artifact -> v7; Node -> 24, Python -> 3.13,
    ubuntu runner/base -> 24.04). Go runtimes are deliberately
    NOT fixed: the target (1.26 vs 1.27) is ambiguous.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .detect import Finding
from .eol import (ACTION_FIX_TARGETS, NODE_FIX_TARGET, PYTHON_FIX_TARGET,
                  UBUNTU_FIX_TARGET, fix_target_for_action)

# Files --fix is allowed to write, relative to the repo root.
ALLOWED_FILES = {
    "package.json",
    ".nvmrc",
    ".node-version",
    ".python-version",
    "pyproject.toml",
    "Dockerfile",
    "docker/Dockerfile",
}
ALLOWED_PREFIXES = (".github/workflows/",)


def _is_allowed(rel: str) -> bool:
    if rel.startswith(".git/") or rel.startswith(".git\\"):
        return False
    if ".." in Path(rel).parts:
        return False
    return rel in ALLOWED_FILES or rel.startswith(ALLOWED_PREFIXES)


@dataclass
class FileEdit:
    rel: str
    old_text: str
    new_text: str
    descriptions: list[str] = field(default_factory=list)


def _replace_first_number(spec: str, target: str):
    """Replace the first number in a version spec, keeping the rest.

    ">=18" -> ">=24", "^20.11.0" -> "^24.11.0", "18.x" -> "24.x".
    Returns None when the spec has no number at all.
    """
    match = re.search(r"\d+", spec)
    if not match:
        return None
    return spec[:match.start()] + target + spec[match.end():]


def _parse_version_tuple(text: str):
    parts = re.findall(r"\d+", str(text))
    return tuple(int(p) for p in parts) if parts else None


def _is_fixable(finding: Finding, as_of) -> bool:
    """Only dated findings that broke already or break within a year."""
    if not finding.eol_known or finding.eol is None:
        return False
    return (finding.eol - as_of).days <= 365


def _fix_action_text(text: str, finding: Finding):
    """Replace `uses: <action>@v<old>` with the verified current major."""
    target = fix_target_for_action(finding.name)
    if target is None:
        return text, 0
    major = re.match(r"v(\d+)", finding.current)
    if not major or major.group(1) == target:
        return text, 0
    pattern = re.compile(
        r"(uses:\s*" + re.escape(finding.name) + r"@)v\d+(?:\.\d+){0,2}"
    )
    new_text, count = pattern.subn(r"\g<1>v" + target, text)
    return new_text, count


def _fix_runner_text(text: str, finding: Finding):
    """ubuntu-22.04 / ubuntu-20.04 runs-on label -> ubuntu-24.04."""
    label = finding.current.strip()
    if not label.startswith("ubuntu-") or label == "ubuntu-latest":
        return text, 0
    if label == f"ubuntu-{UBUNTU_FIX_TARGET}":
        return text, 0
    new_text, count = re.subn(
        r"\b" + re.escape(label) + r"\b", f"ubuntu-{UBUNTU_FIX_TARGET}", text
    )
    return new_text, count


def _fix_node_text(text: str, finding: Finding):
    """Node <24 -> 24, in whichever file the finding came from."""
    source = finding.source
    if source == "package.json":
        match = re.search(r'("node"\s*:\s*")([^"]+)(")', text)
        if not match:
            return text, 0
        new_spec = _replace_first_number(match.group(2), NODE_FIX_TARGET)
        if new_spec is None or new_spec == match.group(2):
            return text, 0
        return (text[:match.start(2)] + new_spec + text[match.end(2):]), 1
    if source in (".nvmrc", ".node-version"):
        stripped = text.strip()
        if not stripped:
            return text, 0
        prefix = "v" if stripped.startswith("v") else ""
        new_text = prefix + NODE_FIX_TARGET + "\n"
        return (new_text, 1) if new_text != text else (text, 0)
    if source in ("Dockerfile", "docker/Dockerfile"):
        new_text, count = re.subn(
            r"(?m)^(FROM\s+node:)(\d+)(.*)$",
            lambda m: m.group(1) + NODE_FIX_TARGET + m.group(3)
            if int(m.group(2)) < int(NODE_FIX_TARGET) else m.group(0),
            text,
        )
        return new_text, count
    return text, 0


def _fix_python_text(text: str, finding: Finding):
    """Python <3.13 -> 3.13, in whichever file the finding came from."""
    source = finding.source
    target_tuple = _parse_version_tuple(PYTHON_FIX_TARGET)
    if source == ".python-version":
        stripped = text.strip()
        if not stripped:
            return text, 0
        new_text = PYTHON_FIX_TARGET + "\n"
        return (new_text, 1) if new_text != text else (text, 0)
    if source == "pyproject.toml":
        match = re.search(r'(requires-python\s*=\s*")([^"]+)(")', text)
        if not match:
            return text, 0
        spec = match.group(2)
        # Ambiguous: an upper bound or a list means the author pinned
        # a range on purpose - do not touch it.
        if "," in spec or "<" in spec or "*" in spec:
            return text, 0
        # Replace the whole major.minor ("3.9" -> "3.13"), not just
        # the first number ("3" -> "3.13" would leave ">=3.13.9").
        new_spec, count = re.subn(r"\d+\.\d+", PYTHON_FIX_TARGET, spec, count=1)
        if count == 0 or new_spec == spec:
            return text, 0
        return (text[:match.start(2)] + new_spec + text[match.end(2):]), 1
    if source in ("Dockerfile", "docker/Dockerfile"):
        def _sub(match):
            version = match.group(2)
            current_tuple = _parse_version_tuple(version)
            if current_tuple and target_tuple and current_tuple < target_tuple:
                return match.group(1) + PYTHON_FIX_TARGET + match.group(3)
            return match.group(0)
        new_text, count = re.subn(
            r"(?m)^(FROM\s+python:)(\d+\.\d+)(.*)$", _sub, text
        )
        return new_text, count
    return text, 0


def _fix_ubuntu_base_text(text: str, finding: Finding):
    """FROM ubuntu:20.04 / 22.04 -> ubuntu:24.04."""
    def _sub(match):
        version = match.group(2)
        if version != UBUNTU_FIX_TARGET:
            return match.group(1) + UBUNTU_FIX_TARGET + match.group(3)
        return match.group(0)
    new_text, count = re.subn(
        r"(?m)^(FROM\s+ubuntu:)(\d+\.\d+)(.*)$", _sub, text
    )
    return new_text, count


def plan_fixes(root, findings, as_of):
    """Return the list of FileEdit objects for the fixable findings.

    Reads files, never writes. Returns [] when nothing is fixable.
    """
    root = Path(root)
    # Group fixable findings by file so each file is read once.
    by_file: dict[str, list[Finding]] = {}
    for finding in findings:
        if not _is_fixable(finding, as_of):
            continue
        if not _is_allowed(finding.source):
            continue
        # Only kinds with a defined, unambiguous transform.
        if finding.kind == "action":
            if fix_target_for_action(finding.name) is None:
                continue
        elif finding.kind == "runner":
            if not finding.current.startswith("ubuntu-"):
                continue
        elif finding.kind == "runtime" and finding.name == "Node.js":
            major = re.match(r"v?(\d+)", finding.current)
            if not major or int(major.group(1)) >= int(NODE_FIX_TARGET):
                continue
        elif finding.kind == "runtime" and finding.name == "Python":
            current_tuple = _parse_version_tuple(finding.current)
            target_tuple = _parse_version_tuple(PYTHON_FIX_TARGET)
            if not current_tuple or not target_tuple or current_tuple >= target_tuple:
                continue
        elif finding.kind == "base-image" and finding.name.startswith("node:"):
            major = re.match(r"(\d+)", finding.current)
            if not major or int(major.group(1)) >= int(NODE_FIX_TARGET):
                continue
        elif finding.kind == "base-image" and finding.name.startswith("python:"):
            current_tuple = _parse_version_tuple(finding.current)
            target_tuple = _parse_version_tuple(PYTHON_FIX_TARGET)
            if not current_tuple or not target_tuple or current_tuple >= target_tuple:
                continue
        elif finding.kind == "base-image" and finding.name.startswith("ubuntu:"):
            if finding.current == UBUNTU_FIX_TARGET:
                continue
        else:
            # Go runtimes, dependencies, unknown base images and
            # anything else: no unambiguous target, leave untouched.
            continue
        by_file.setdefault(finding.source, []).append(finding)

    edits: list[FileEdit] = []
    for rel, file_findings in sorted(by_file.items()):
        path = root / rel
        try:
            original = path.read_text(encoding="utf-8")
        except Exception:
            continue
        text = original
        descriptions: list[str] = []
        total = 0
        for finding in file_findings:
            if finding.kind == "action":
                text, count = _fix_action_text(text, finding)
                if count:
                    descriptions.append(
                        f"{finding.name} {finding.current} -> "
                        f"v{fix_target_for_action(finding.name)}")
            elif finding.kind == "runner":
                text, count = _fix_runner_text(text, finding)
                if count:
                    descriptions.append(
                        f"runner {finding.current} -> ubuntu-{UBUNTU_FIX_TARGET}")
            elif finding.name == "Node.js" or (
                finding.kind == "base-image" and finding.name.startswith("node:")
            ):
                text, count = _fix_node_text(text, finding)
                if count:
                    descriptions.append(f"Node.js {finding.current} -> {NODE_FIX_TARGET}")
            elif finding.name == "Python" or (
                finding.kind == "base-image" and finding.name.startswith("python:")
            ):
                text, count = _fix_python_text(text, finding)
                if count:
                    descriptions.append(f"Python {finding.current} -> {PYTHON_FIX_TARGET}")
            elif finding.kind == "base-image" and finding.name.startswith("ubuntu:"):
                text, count = _fix_ubuntu_base_text(text, finding)
                if count:
                    descriptions.append(f"Ubuntu {finding.current} -> {UBUNTU_FIX_TARGET}")
            total += count
        if total and text != original:
            edits.append(FileEdit(rel, original, text, descriptions))
    return edits


def render_diff(edits):
    """Exact unified diff for a list of FileEdits (a/ b/ headers)."""
    out = []
    for edit in edits:
        diff = difflib.unified_diff(
            edit.old_text.splitlines(keepends=True),
            edit.new_text.splitlines(keepends=True),
            fromfile=f"a/{edit.rel}",
            tofile=f"b/{edit.rel}",
        )
        out.extend(diff)
    return "".join(out)


def apply_edits(root, edits):
    """Write the edits to disk. Returns the number of files changed.

    Only writes files inside root that plan_fixes already vetted.
    """
    root = Path(root).resolve()
    changed = 0
    for edit in edits:
        if not _is_allowed(edit.rel):
            continue
        path = (root / edit.rel).resolve()
        if root not in path.parents and path != root:
            continue
        path.write_text(edit.new_text, encoding="utf-8")
        changed += 1
    return changed
