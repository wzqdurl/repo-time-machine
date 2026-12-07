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
                       # | api | framework | service (v7)
    name: str          # e.g. "Node.js", "actions/checkout"
    current: str       # version / tag as found, e.g. "20", "v3", "node:18-alpine"
    source: str        # relative file path where it was found
    eol: object = None          # datetime.date or None
    eol_known: bool = False
    note: str = ""
    action: str = ""   # what to do about it
    extra: str = ""    # dependency spec, image tag, etc.
    ecosystem: str = ""         # OSV ecosystem ("npm", "PyPI", "Go", "RubyGems") or ""
    exact_version: str = ""     # pinned/locked version actually installed, or ""
    vulns: list = field(default_factory=list)  # OSV records (see osv.py), filled in by the CLI
    vuln_status: str = ""       # "ok" | "unavailable" | "not-pinned" | "" (not checked yet)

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


def _java_finding(current, source, extra=""):
    major = _major(current)
    if major is None:
        return None
    eol, note, known = lookup("java", major)
    if eol is not None:
        action = f"Upgrade to Java 21 (LTS until 2028-09-30) or Java 25 before {eol}."
    elif known:
        action = "Still supported; check the Oracle JDK release schedule."
    else:
        action = "Check the Java release schedule at endoflife.date/oracle-jdk."
    return Finding("runtime", "Java", str(current), source, eol, known, note, action, extra)


def _dotnet_finding(current, source, extra=""):
    major = _major(current)
    if major is None:
        return None
    eol, note, known = lookup("dotnet", major)
    if eol is not None:
        action = f"Upgrade to .NET 10 (LTS until 2028-11-14) before {eol}."
    elif known:
        action = "Still supported; check the .NET release schedule."
    else:
        action = "Check the .NET release schedule at endoflife.date/dotnetcore."
    return Finding("runtime", ".NET", str(current), source, eol, known, note, action, extra)


def _postgres_finding(current, source, extra=""):
    version = _python_minor(current) or _major(current)
    if version is None:
        return None
    eol, note, known = lookup("postgres", version)
    if eol is not None:
        action = f"Upgrade to PostgreSQL 17 or newer before {eol}."
    elif known:
        action = "Still supported; check the PostgreSQL release schedule."
    else:
        action = "Check the PostgreSQL release schedule at endoflife.date/postgresql."
    return Finding("runtime", "PostgreSQL", str(current), source, eol, known, note, action, extra)


def _mysql_finding(current, source, extra=""):
    version = _python_minor(current) or _major(current)
    if version is None:
        return None
    eol, note, known = lookup("mysql", version)
    if eol is not None:
        action = f"Upgrade to MySQL 8.4 (LTS until 2032-04-30) before {eol}."
    elif known:
        action = "Still supported; check the MySQL release schedule."
    else:
        action = "Check the MySQL release schedule at endoflife.date/mysql."
    return Finding("runtime", "MySQL", str(current), source, eol, known, note, action, extra)


def _redis_finding(current, source, extra=""):
    version = _python_minor(current) or _major(current)
    if version is None:
        return None
    eol, note, known = lookup("redis", version)
    if eol is not None:
        action = f"Upgrade to Redis 8.2 (until 2030-09-01) before {eol}."
    elif known:
        action = "Still supported; check the Redis release schedule."
    else:
        action = "Check the Redis release schedule at endoflife.date/redis."
    return Finding("runtime", "Redis", str(current), source, eol, known, note, action, extra)


def _nginx_finding(current, source, extra=""):
    version = _python_minor(current) or _major(current)
    if version is None:
        return None
    eol, note, known = lookup("nginx", version)
    if eol is not None:
        action = f"Upgrade to nginx 1.28 (stable until 2026-04-14) or newer before {eol}."
    elif known:
        action = "Still supported; check the nginx release schedule."
    else:
        action = ("Check the nginx release schedule at endoflife.date/nginx. "
                  "Mainline releases are superseded by the next release — use a stable branch.")
    return Finding("runtime", "nginx", str(current), source, eol, known, note, action, extra)


def _exact_npm(spec):
    """Exact npm version (\"4.17.20\") or None for a range."""
    match = re.match(r"^v?(\d+\.\d+\.\d+)$", str(spec).strip())
    return match.group(1) if match else None


def _exact_pypi(spec):
    """Exact PyPI version from \"==1.2.3\" (no wildcards), or None."""
    match = re.match(r"^==\s*v?(\d+(?:\.\d+)*)$", str(spec).strip())
    return match.group(1) if match else None


def _exact_ruby(spec):
    match = re.match(r"^v?(\d+\.\d+\.\d+)$", str(spec).strip())
    return match.group(1) if match else None


def _dep_finding(name, current, source, ecosystem, extra, exact_version=""):
    """A dependency finding. exact_version is set only when the
    version is pinned or locked — only then can OSV check it."""
    return Finding(
        "dependency", name, str(current), source, None, False,
        f"No EOL date is tracked for individual {ecosystem} packages - check the package's own releases. "
        "Vulnerabilities are checked against OSV.dev when the version is exact.",
        "Check the package's changelog / releases for deprecations before your next major upgrade.",
        extra, ecosystem, exact_version,
    )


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
            exact = _exact_npm(spec)
            findings.append(_dep_finding(
                name, str(spec), "package.json", "npm", section,
                exact_version=exact or "",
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
            spec = match.group(2).strip() or "(unpinned)"
            exact = _exact_pypi(spec) if spec != "(unpinned)" else None
            findings.append(_dep_finding(
                match.group(1), spec, name, "PyPI", "pip",
                exact_version=exact or "",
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
            spec = match.group(2).strip() or "(unpinned)"
            exact = _exact_pypi(spec) if spec != "(unpinned)" else None
            findings.append(_dep_finding(
                match.group(1), spec, "pyproject.toml", "PyPI", "pyproject",
                exact_version=exact or "",
            ))
    tool = data.get("tool") or {}
    poetry = tool.get("poetry") or {}
    for dep in (poetry.get("dependencies") or {}):
        if dep.lower() == "python":
            continue
        spec = str((poetry.get("dependencies") or {}).get(dep))
        exact = _exact_pypi(spec)
        findings.append(_dep_finding(
            dep, spec, "pyproject.toml", "PyPI", "poetry",
            exact_version=exact or "",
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
            spec = match.group(2) or "(unpinned)"
            exact = _exact_ruby(spec) if spec != "(unpinned)" else None
            findings.append(_dep_finding(
                match.group(1), spec, "Gemfile", "RubyGems", "bundler",
                exact_version=exact or "",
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
                findings.append(_dep_finding(
                    parts[0], parts[1], "go.mod", "Go", "go.mod",
                    exact_version=parts[1],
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
            elif base in ("eclipse-temurin", "openjdk", "temurin"):
                version = tag.split("-")[0]
                finding = _java_finding(version, name, f"FROM {image}")
            elif base in ("maven", "gradle"):
                # maven:3.9-eclipse-temurin-17 -> Java 17
                match = re.search(r"temurin-(\d+)", tag)
                if match:
                    finding = _java_finding(match.group(1), name, f"FROM {image}")
            elif base in ("postgres", "postgresql"):
                version = tag.split("-")[0]
                finding = _postgres_finding(version, name, f"FROM {image}")
            elif base in ("mysql",):
                version = tag.split("-")[0]
                finding = _mysql_finding(version, name, f"FROM {image}")
            elif base in ("redis",):
                version = tag.split("-")[0]
                finding = _redis_finding(version, name, f"FROM {image}")
            elif base in ("nginx",):
                version = tag.split("-")[0]
                finding = _nginx_finding(version, name, f"FROM {image}")
            elif base.startswith("mcr.microsoft.com/dotnet/"):
                version = tag.split("-")[0]
                finding = _dotnet_finding(version, name, f"FROM {image}")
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


def _service_finding(service, image, source, extra=""):
    """One finding for a docker-compose service.

    The image is dated through the same per-base lookups the
    Dockerfile uses. `latest` (or no tag at all) is an explicit
    risk — the image moves under you — not a version to date.
    """
    base, _, tag = image.partition(":")
    tag = tag or "latest"
    if tag == "latest":
        return Finding(
            "service", f"service {service} ({image})", "latest", source,
            None, False,
            f"Service {service!r} uses {image}:latest — unpinned. The "
            "image moves under you; a rebuild can silently change the "
            "version, and there is no EOL date to plan against.",
            "Pin the image to a version (e.g. postgres:17) so its "
            "lifecycle is visible.",
            extra or f"service {service}",
        )
    finding = None
    if base in ("node",):
        finding = _node_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("python",):
        finding = _python_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("golang", "go"):
        finding = _go_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("ruby",):
        finding = _ruby_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("ubuntu",):
        finding = _ubuntu_finding(tag, source, f"image {image}")
    elif base in ("eclipse-temurin", "openjdk", "temurin"):
        finding = _java_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("postgres", "postgresql"):
        finding = _postgres_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("mysql",):
        finding = _mysql_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("redis",):
        finding = _redis_finding(tag.split("-")[0], source, f"image {image}")
    elif base in ("nginx",):
        finding = _nginx_finding(tag.split("-")[0], source, f"image {image}")
    elif base.startswith("mcr.microsoft.com/dotnet/"):
        finding = _dotnet_finding(tag.split("-")[0], source, f"image {image}")
    if finding is None:
        return Finding(
            "service", f"service {service} ({image})", tag, source,
            None, False,
            "No EOL date is tracked for this image - verify the image's own lifecycle.",
            "Check the image's official page for its support window.",
            extra or f"service {service}",
        )
    finding.kind = "service"
    finding.name = f"service {service} ({image})"
    # Keep the lookup version as `current` (e.g. "14", not
    # "14-alpine") so the migration grouping merges this service
    # with the same image pinned in a Dockerfile.
    finding.extra = extra or f"service {service}"
    return finding


def _compose_files(root):
    """Compose files at the repo root, including suffixed ones
    (docker-compose.local.yml, compose.prod.yaml, ...)."""
    seen = []
    for pattern in ("docker-compose*.yml", "docker-compose*.yaml",
                    "compose*.yml", "compose*.yaml"):
        for path in sorted(root.glob(pattern)):
            if path.name not in seen:
                seen.append(path.name)
    return [root / name for name in seen]


def detect_compose(root, findings, skipped):
    """docker-compose.yml / compose.yaml: every service, by name.

    The same service defined identically in several compose files
    (compose.yml + compose.override.yml) is ONE finding, with the
    extra files listed — not one finding per file.
    """
    seen_services: dict[tuple, object] = {}
    for path in _compose_files(root):
        text = _read_text(path)
        if text is None:
            continue
        name = path.name
        in_services = False
        service = None
        service_image = None
        service_build = False

        def flush():
            if service is None:
                return
            if service_image is not None:
                if service_image.startswith("$"):
                    skipped.append(f"{name}: service {service} image "
                                   f"{service_image} (variable, cannot resolve)")
                    return
                finding = _service_finding(service, service_image, name)
                key = (service, service_image)
            elif service_build:
                finding = Finding(
                    "service", f"service {service}", "(build)",
                    name, None, False,
                    f"Service {service!r} builds from source — no versioned "
                    "image to date. The Dockerfile it builds from is "
                    "checked separately.",
                    "If the build pins a base image, that image's lifecycle "
                    "is what matters.",
                    f"service {service}",
                )
                key = (service, "(build)")
            else:
                return
            existing = seen_services.get(key)
            if existing is not None:
                if name not in existing.extra:
                    existing.extra += f", also in {name}"
                return
            seen_services[key] = finding
            findings.append(finding)

        for raw in text.splitlines():
            line = raw.split("#", 1)[0].rstrip()
            if not line.strip():
                continue
            indent = len(line) - len(line.lstrip())
            stripped = line.strip()
            if indent == 0:
                flush()
                service = None
                service_image = None
                service_build = False
                in_services = stripped.startswith("services:")
                continue
            if not in_services:
                continue
            if indent == 2 and stripped.endswith(":"):
                flush()
                service = stripped[:-1].strip().strip("'\"")
                service_image = None
                service_build = False
                continue
            if service is None:
                continue
            match = re.match(r"image:\s*['\"]?([^\s'\"]+)['\"]?", stripped)
            if match:
                service_image = match.group(1)
                continue
            if re.match(r"build:\s*\S", stripped) or stripped == "build:":
                service_build = True
        flush()


def detect_java_version(root, findings, skipped):
    path = root / ".java-version"
    text = _read_text(path)
    if text is None:
        return
    version = text.strip().splitlines()[0].strip() if text.strip() else ""
    if version:
        finding = _java_finding(version, ".java-version")
        if finding:
            findings.append(finding)


def detect_pom_xml(root, findings, skipped):
    """Maven pom.xml: java.version / maven.compiler.release|source|target."""
    path = root / "pom.xml"
    text = _read_text(path)
    if text is None:
        return
    match = re.search(r"<java\.version>(\d+)</java\.version>", text)
    if not match:
        match = re.search(r"<maven\.compiler\.(?:release|source|target)>(\d+)</maven\.compiler\.(?:release|source|target)>", text)
    if match:
        finding = _java_finding(match.group(1), "pom.xml", f"java {match.group(1)}")
        if finding:
            findings.append(finding)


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


def _apply_locked(findings, locked, source, ecosystem, transitive_label):
    """Merge a lockfile's exact versions into the findings.

    locked: {name: exact_version}. A dependency already listed from
    a manifest gets its exact locked version (that is what is really
    installed); anything only in the lockfile is added as a
    transitive dependency.
    """
    by_name = {}
    for finding in findings:
        if finding.kind == "dependency" and finding.ecosystem == ecosystem:
            by_name.setdefault(finding.name.lower(), finding)
    for name, version in sorted(locked.items()):
        existing = by_name.get(name.lower())
        if existing is not None:
            existing.current = version
            existing.exact_version = version
            existing.source = source
            existing.extra = f"locked (exact version from {source})"
        else:
            findings.append(_dep_finding(
                name, version, source, ecosystem, transitive_label,
                exact_version=version,
            ))


def detect_package_lock(root, findings, skipped):
    """package-lock.json: exact versions for direct + transitive npm deps."""
    path = root / "package-lock.json"
    data = _read_json(path)
    if data is None:
        if path.exists():
            skipped.append("package-lock.json (unreadable JSON)")
        return
    locked = {}
    packages = data.get("packages") or {}
    if packages:
        for key, entry in packages.items():
            if not key.startswith("node_modules/"):
                continue
            name = key[len("node_modules/"):].split("/node_modules/")[-1]
            version = (entry or {}).get("version")
            if name and version:
                locked.setdefault(name, str(version))
    else:  # lockfile v1: "dependencies" tree
        def walk(deps):
            for name, entry in (deps or {}).items():
                version = (entry or {}).get("version")
                if version:
                    locked.setdefault(name, str(version))
                walk((entry or {}).get("dependencies"))
        walk(data.get("dependencies"))
    if locked:
        _apply_locked(findings, locked, "package-lock.json", "npm",
                      "transitive dependency (lockfile only)")


def detect_pipfile_lock(root, findings, skipped):
    path = root / "Pipfile.lock"
    data = _read_json(path)
    if data is None:
        if path.exists():
            skipped.append("Pipfile.lock (unreadable JSON)")
        return
    locked = {}
    for section in ("default", "develop"):
        for name, entry in (data.get(section) or {}).items():
            version = (entry or {}).get("version", "")
            exact = _exact_pypi(version)
            if exact:
                locked[name] = exact
    if locked:
        _apply_locked(findings, locked, "Pipfile.lock", "PyPI",
                      "transitive dependency (lockfile only)")


def detect_poetry_lock(root, findings, skipped):
    path = root / "poetry.lock"
    if not path.exists():
        return
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except Exception:
        skipped.append("poetry.lock (unreadable TOML)")
        return
    locked = {}
    for package in data.get("package") or []:
        name = package.get("name")
        version = package.get("version")
        if name and version:
            locked[name] = str(version)
    if locked:
        _apply_locked(findings, locked, "poetry.lock", "PyPI",
                      "transitive dependency (lockfile only)")


def detect_gemfile_lock(root, findings, skipped):
    """Gemfile.lock: the GEM specs section lists exact gem versions."""
    path = root / "Gemfile.lock"
    text = _read_text(path)
    if text is None:
        return
    locked = {}
    in_specs = False
    for line in text.splitlines():
        if line.strip() == "GEM":
            in_specs = True
            continue
        if in_specs:
            if line and not line.startswith((" ", "\t")):
                break
            match = re.match(r"\s{4}([A-Za-z0-9_.\-]+) \(([^)]+)\)", line)
            if match:
                locked[match.group(1)] = match.group(2)
    if locked:
        _apply_locked(findings, locked, "Gemfile.lock", "RubyGems",
                      "transitive dependency (lockfile only)")


def detect_go_sum(root, findings, skipped):
    """go.sum: exact module versions (direct + transitive)."""
    path = root / "go.sum"
    text = _read_text(path)
    if text is None:
        return
    locked = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and "/" in parts[0]:
            version = parts[1]
            # go.sum has two lines per module: the module hash and
            # the /go.mod hash ("v1.2.3/go.mod"). Only the first is
            # a version; the second is a hash reference, not a version.
            if version.endswith("/go.mod"):
                continue
            locked.setdefault(parts[0], version)
    if locked:
        _apply_locked(findings, locked, "go.sum", "Go",
                      "transitive dependency (lockfile only)")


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
    detect_compose(root, findings, skipped)
    detect_java_version(root, findings, skipped)
    detect_pom_xml(root, findings, skipped)
    detect_workflows(root, findings, skipped)
    # v7: external APIs, services and frameworks. The import is lazy
    # (inside the function) because apis.py imports Finding from
    # this module — a top-level import would be circular.
    from .apis import detect_apis, detect_composer, detect_frameworks
    detect_composer(root, findings, skipped)
    detect_apis(root, findings, skipped)
    # Lockfiles last: they resolve the exact installed versions of
    # the dependencies the manifests only range-pin.
    detect_package_lock(root, findings, skipped)
    detect_pipfile_lock(root, findings, skipped)
    detect_poetry_lock(root, findings, skipped)
    detect_gemfile_lock(root, findings, skipped)
    detect_go_sum(root, findings, skipped)
    # Frameworks after the lockfiles, so the cycle comes from the
    # exact installed version when one is known.
    detect_frameworks(root, findings, skipped)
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
