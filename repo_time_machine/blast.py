"""blast-radius: for each expired item, show WHERE it bites.

A report that says "Node 18 is expired" is a fact. A report that
says "Node 18 is pinned in 3 files and referenced on 5 lines, and
the workflows that run on it are X and Y" is a result a maintainer
can act on. This module measures that, from the repo's own files.

Scope, stated plainly so the numbers are checkable: the search runs
over the config and workflow files that can pin a version
(package.json, requirements*.txt, pyproject.toml, go.mod,
Dockerfile(s), .nvmrc / .node-version / .python-version, and
.github/workflows/*.yml). It does not grep all source code for a
bare version number — "18" appears everywhere, and that count
would be noise, not evidence. Every reference it reports is an
exact pin string (e.g. `actions/checkout@v4`, `node:18-alpine`,
`>=18`, `python:3.9-slim`, `ubuntu-22.04`) with file and line.
"""
from __future__ import annotations

import re
from pathlib import Path

# Files whose contents can pin a version. Everything else is out
# of scope for blast-radius (see the module docstring).
CONFIG_NAMES = {
    "package.json", "requirements.txt", "requirements-dev.txt",
    "pyproject.toml", "go.mod", "Dockerfile", ".nvmrc",
    ".node-version", ".python-version",
}
CONFIG_SUFFIXES = (".txt", ".toml", ".json", ".yml", ".yaml")


def _is_config_file(path, root):
    rel = str(path.relative_to(root))
    if rel.startswith(".github/workflows/"):
        return True
    if path.name in CONFIG_NAMES:
        return True
    if path.name == "Dockerfile" or path.parent.name == "docker" and path.name == "Dockerfile":
        return True
    if path.name.startswith("requirements") and path.suffix == ".txt":
        return True
    return False


def _config_files(root):
    root = Path(root)
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.suffix == ".py" and path.name not in CONFIG_NAMES:
            continue
        if _is_config_file(path, root):
            files.append(path)
    return files


def _major(version):
    match = re.match(r"v?(\d+)", str(version).strip())
    return match.group(1) if match else None


def _minor(version):
    match = re.match(r"v?(\d+\.\d+)", str(version).strip())
    return match.group(1) if match else None


def pin_strings(finding):
    """Exact pin strings to search for, for one finding.

    Only literal pins — never a bare number, which would match
    unrelated lines. Returns [] when no exact pin exists.
    """
    if finding.kind == "action":
        major = _major(finding.current)
        if major:
            return [f"{finding.name}@v{major}"]
        return [f"{finding.name}@{finding.current}"]
    if finding.kind == "runner":
        return [finding.current]
    if finding.kind == "base-image":
        return [finding.name]
    if finding.name == "Node.js":
        major = _major(finding.current)
        if not major:
            return []
        return [f"node:{major}", f'"{major}', f">={major}", f"{major}\n"]
    if finding.name == "Python":
        minor = _minor(finding.current)
        if not minor:
            return []
        return [f"python:{minor}", f'"{minor}"', f">={minor}", f"{minor}\n"]
    if finding.name == "Go":
        minor = _minor(finding.current)
        return [f"go {minor}"] if minor else []
    if finding.name == "Ubuntu":
        return [f"ubuntu:{finding.current}"]
    return []


def blast_radius(root, findings):
    """Group dated findings by (name, current) and find every exact
    reference to each pin in the repo's config/workflow files.

    Returns a list of dicts, earliest EOL first:
      {"finding", "refs": [(rel, lineno, line)], "files": [rel],
       "file_count", "ref_count"}
    """
    root = Path(root)
    files = _config_files(root)
    texts = {}
    for path in files:
        try:
            texts[str(path.relative_to(root))] = path.read_text(
                encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue

    groups = {}
    order = []
    for finding in findings:
        if not finding.eol_known or finding.eol is None:
            continue
        # Group by (EOL date, version) — the same rule as the
        # migration groups in report.py: Node 18 in package.json,
        # .nvmrc and "FROM node:18-alpine" is ONE migration, not
        # three, even though the Dockerfile finding is named
        # "node:18-alpine" and the runtime finding "Node.js".
        key = (finding.eol, str(finding.current))
        if key not in groups:
            groups[key] = {"findings": [], "refs": []}
            order.append(key)
        groups[key]["findings"].append(finding)
    for key in order:
        group_findings = groups[key]["findings"]
        # Representative: prefer the plain runtime finding.
        representative = next(
            (f for f in group_findings if f.kind == "runtime"),
            group_findings[0])
        pins = []
        for finding in group_findings:
            for pin in pin_strings(finding):
                if pin not in pins:
                    pins.append(pin)
        seen_lines = set()
        for rel, lines in texts.items():
            for lineno, line in enumerate(lines, 1):
                # Match against the line plus its newline, so a pin
                # like "18\n" matches a bare .nvmrc line ("18").
                if any(pin in line or pin in line + "\n" for pin in pins):
                    marker = (rel, lineno)
                    if marker in seen_lines:
                        continue
                    seen_lines.add(marker)
                    groups[key]["refs"].append(
                        (rel, lineno, line.strip()[:160]))
        # Every finding's own source file is part of the blast
        # radius, even if the pin string there is spelled differently
        # (e.g. an engines range). It is listed, not double-counted.
        for finding in group_findings:
            if finding.source not in [ref[0] for ref in groups[key]["refs"]]:
                groups[key]["refs"].append((finding.source, 0, "(pinned here — see finding)"))
        groups[key]["finding"] = representative
    out = []
    for key in order:
        group = groups[key]
        refs = sorted(group["refs"], key=lambda r: (r[0], r[1]))
        files_hit = sorted({ref[0] for ref in refs})
        out.append({
            "finding": group["finding"],
            "refs": refs,
            "files": files_hit,
            "file_count": len(files_hit),
            "ref_count": len([r for r in refs if r[1] > 0]),
        })
    out.sort(key=lambda g: (g["finding"].eol is None, g["finding"].eol))
    return out


def render_blast_radius(groups):
    """Markdown section for a blast-radius result."""
    lines = ["## Blast radius — where each expired item bites", ""]
    if not groups:
        lines.append("_No dated items found, so there is nothing to trace._")
        lines.append("")
        return "\n".join(lines)
    for group in groups:
        finding = group["finding"]
        name = f"{finding.name} {finding.current}"
        lines.append(f"### {name} — EOL {finding.eol}")
        lines.append("")
        lines.append(f"Pinned in **{group['file_count']} file(s)**, "
                     f"**{group['ref_count']} exact reference(s)** in config/workflow files.")
        lines.append("")
        for rel, lineno, line in group["refs"]:
            where = f"{rel}:{lineno}" if lineno else rel
            lines.append(f"- `{where}` — `{line}`")
        lines.append("")
    return "\n".join(lines)
