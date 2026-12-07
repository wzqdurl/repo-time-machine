"""External APIs and services (v7): what the repo calls outside
itself, and whether that outside is still alive.

Two things, both with real dates or honestly unknown:

  * AI model strings and API version headers found in source code
    (OpenAI, Anthropic, Google Gemini, GitHub API, Stripe). A model
    with a published shutdown date gets a dated finding; a model
    with no published shutdown date is reported as unknown, never
    guessed. Stripe has no removal date at all — Stripe supports old
    API versions indefinitely for existing integrations — so a pinned
    Stripe version is reported as "check the changelog", not dated.
  * Framework versions with a published lifecycle (Django, Laravel,
    Rails, Angular, PHP), from the dependency the repo already
    declares. Dates come from endoflife.date, verified 2026-12-07
    (see SOURCES.md). React has no EOL and is deliberately not
    listed — it would be invented.

Design rules:
  * --fix never touches API calls or model strings. Only a human
    who understands what the call does should change it. The
    finding's action says exactly that.
  * This file itself carries `repo-time-machine: no-api-scan`: its
    tables are data (model ids and header examples), not usage —
    scanning them would flag every retired model as a live call.
  * Test, example and fixture directories (tests/, test/,
    __tests__/, spec/, examples/, fixtures/) are NOT scanned for
    API usage: mocks and fixtures would drown the signal with
    model strings that never run in production. Real code is
    scanned; the exclusion is stated in the report, not hidden.
  * A model string is only a finding when it looks like a model:
    a quoted string starting with gpt-, claude-, gemini-, o1-, o3-,
    whisper-, tts-, text-davinci-, text-embedding-, dall-e-, or
    the bare GPT-3 names (davinci, curie, babbage, ada). Anything
    else is ignored, not guessed.
  * Detection is text search, not execution: files are read, never
    run. Unreadable files are skipped and recorded.

Standard library only.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from .detect import Finding, _dep_finding, _read_json, _read_text
from .eol import lookup, parse_date

# ---------------------------------------------------------------------------
# AI model retirements: {model: (shutdown_date, replacement)}
# Dates verified 2026-12-07 (see SOURCES.md). The OpenAI deprecations
# page (platform.openai.com/docs/deprecations) lists only upcoming
# shutdowns; the historical dates below are the ones the page used to
# list and that secondary sources transcribe from it verbatim.
# ---------------------------------------------------------------------------

OPENAI_MODELS = {
    # GPT-3 base models and the InstructGPT completions family:
    # retired 2024-01-04 (OpenAI deprecations page, Jan 2024).
    "davinci": ("2024-01-04", "davinci-002"),
    "curie": ("2024-01-04", "babbage-002"),
    "babbage": ("2024-01-04", "babbage-002"),
    "ada": ("2024-01-04", "babbage-002"),
    "text-davinci-003": ("2024-01-04", "gpt-3.5-turbo-instruct"),
    "text-davinci-002": ("2024-01-04", "gpt-3.5-turbo-instruct"),
    "text-davinci-001": ("2024-01-04", "gpt-3.5-turbo-instruct"),
    # Dated snapshots, retired 2024-09-13.
    "gpt-3.5-turbo-0301": ("2024-09-13", "gpt-3.5-turbo"),
    "gpt-3.5-turbo-0613": ("2024-09-13", "gpt-3.5-turbo"),
    "gpt-3.5-turbo-16k-0613": ("2024-09-13", "gpt-3.5-turbo"),
    # Later snapshots. gpt-4-0314 was first announced for 2024-06-13
    # and then extended; the shutdown recorded on the deprecations
    # page is 2026-03-26.
    "gpt-4-0314": ("2026-03-26", "gpt-4o"),
    "gpt-4-0613": ("2026-10-23", "gpt-4o"),
    "gpt-3.5-turbo-0125": ("2026-10-23", "gpt-3.5-turbo"),
    "gpt-4-turbo-2024-04-09": ("2026-10-23", "gpt-4o"),
    # Upcoming shutdowns, read from the live deprecations page 2026-12-07.
    "gpt-5-2025-08-07": ("2026-12-11", "gpt-6.2-sol"),
    "gpt-5-mini-2025-08-07": ("2026-12-11", "gpt-6.1-terra"),
    "gpt-5-nano-2025-08-07": ("2026-12-11", "gpt-6-luna"),
    "tts-1": ("2027-01-06", "gpt-realtime-2.1-mini"),
    "tts-1-hd": ("2027-01-06", "gpt-realtime-2.1-mini"),
    "gpt-4o-mini-tts-2025-03-20": ("2027-01-06", "gpt-realtime-2.1-mini"),
    "gpt-4o-2024-08-06": ("2027-01-14", "gpt-6-luna"),
    "gpt-4o-2024-11-20": ("2027-01-14", "gpt-6-luna"),
    "gpt-4o-mini-2024-07-18": ("2027-01-14", "gpt-6-luna"),
    "gpt-4.1-2025-04-14": ("2027-01-14", "gpt-6-luna"),
    "gpt-4.1-mini-2025-04-14": ("2027-01-14", "gpt-6-luna"),
    "whisper-1": ("2027-02-26", "gpt-live-transcribe"),
}

ANTHROPIC_MODELS = {
    # Anthropic model deprecations page (docs.anthropic.com):
    # Claude 1 / Instant retired 2024-11-06; Claude 2 / 2.1 and
    # Claude 3 Sonnet retired 2025-07-21; Claude 3.5 Sonnet
    # (both snapshots) retired 2025-10-28.
    "claude-instant-1.2": ("2024-11-06", "claude-haiku-4-5"),
    "claude-2.0": ("2025-07-21", "claude-opus-4-8"),
    "claude-2.1": ("2025-07-21", "claude-opus-4-8"),
    "claude-3-sonnet-20240229": ("2025-07-21", "claude-sonnet-4-5"),
    "claude-3-5-sonnet-20240620": ("2025-10-28", "claude-sonnet-4-5"),
    "claude-3-5-sonnet-20241022": ("2025-10-28", "claude-sonnet-4-5"),
}

GEMINI_MODELS = {
    # Google Gemini API changelog: the 1.5 family was shut down
    # 2025-09-29 (gemini-1.5-pro, gemini-1.5-flash,
    # gemini-1.5-flash-8b).
    "gemini-1.5-pro": ("2025-09-29", "gemini-2.5-pro"),
    "gemini-1.5-flash": ("2025-09-29", "gemini-2.5-flash"),
    "gemini-1.5-flash-8b": ("2025-09-29", "gemini-2.5-flash"),
}

MODEL_TABLES = {
    "OpenAI": OPENAI_MODELS,
    "Anthropic": ANTHROPIC_MODELS,
    "Google Gemini": GEMINI_MODELS,
}

# GitHub REST API versions. 2022-11-28 is supported until
# 2028-03-10; 2026-03-10 is current with no end of support
# scheduled (GitHub docs, API versions page, checked 2026-12-07).
GITHUB_API_VERSIONS = {
    "2022-11-28": ("2028-03-10", "2026-03-10"),
    "2026-03-10": (None, None),
}

# Anthropic API version header. 2023-06-01 is the current version;
# no retirement has been announced.
ANTHROPIC_API_VERSIONS = {
    "2023-06-01": (None, None),
}

# A quoted string that looks like an AI model id.
_MODEL_RE = re.compile(
    r"""["']((?:gpt|claude|gemini|o1|o3|o4|whisper|tts|dall-e|text-davinci|text-embedding)[\w.\-]*|davinci|curie|babbage|ada)["']"""
)
# model= / model: / "model": assignments, and *_MODEL= env lines.
_MODEL_ASSIGN_RE = re.compile(
    r"""(?:model|MODEL)\s*[:=]\s*["']?([A-Za-z0-9][\w.\-]*)["']?"""
)
# Version headers in code: "Stripe-Version": "2024-06-20", etc.
_HEADER_RE = re.compile(
    r"""(?i)(stripe-version|x-github-api-version|anthropic-version)["'\]\s:=\[]+["']?(\d{4}-\d{2}-\d{2}(?:\.[\w\-]+)?)["']?"""
)

# Directories never scanned for API usage (fixtures/mocks, see
# module docstring). Any path component matching one of these is
# skipped.
_SKIP_DIRS = {"tests", "test", "__tests__", "spec", "examples",
              "fixtures", ".git", "node_modules", "__pycache__",
              ".venv", "venv", "dist", "build"}

_CODE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rb"}
_ENV_NAMES = {".env", ".env.example", ".env.local", ".env.production",
              ".env.development", ".env.test"}


def _model_vendor(model):
    """Which table a model id belongs to, by prefix."""
    if model.startswith(("gpt", "o1", "o3", "o4", "whisper", "tts",
                         "dall-e", "text-davinci", "text-embedding",
                         "davinci", "curie", "babbage", "ada")):
        return "OpenAI"
    if model.startswith("claude"):
        return "Anthropic"
    if model.startswith("gemini"):
        return "Google Gemini"
    return None


# Model ids without a version number (rolling aliases and the bare
# GPT-3 names). Anything else must be a table entry or start with a
# version digit after the prefix — "gpt_call" (a function name, not
# a model) is not a model, and neither is "gpt_client".
_MODEL_ALIASES = {
    "gpt-3.5-turbo", "gpt-4", "gpt-4o", "gpt-4-turbo", "gpt-4o-mini",
    "gpt-35-turbo", "claude-instant", "davinci", "curie", "babbage",
    "ada", "text-embedding-ada-002", "text-embedding-3-small",
    "text-embedding-3-large",
}
_MODEL_VERSIONED_RE = re.compile(
    r"^(?:gpt|claude|gemini|o1|o3|o4|whisper|tts|dall-e|text-davinci|text-embedding)-\d"
)


def _looks_like_model(model):
    """True when a string is plausibly a model id, not a variable
    or function name that happens to start with gpt-."""
    if model in _MODEL_ALIASES:
        return True
    for table in MODEL_TABLES.values():
        if model in table:
            return True
    return bool(_MODEL_VERSIONED_RE.match(model))


def _model_finding(model, source, context=""):
    """One finding for a model id found in code.

    Dated when the shutdown is in the table; otherwise unknown with
    the vendor page to check. A retired model breaks every call to
    it — the action says to migrate, and --fix never does it.
    """
    vendor = _model_vendor(model)
    table = MODEL_TABLES.get(vendor, {}) if vendor else {}
    entry = table.get(model)
    if entry is not None:
        shutdown_text, replacement = entry
        shutdown = parse_date(shutdown_text)
        return Finding(
            "api", f"{vendor} model", model, source, shutdown, True,
            f"{vendor} model {model} shuts down {shutdown_text} "
            f"(see SOURCES.md).",
            f"Migrate to {replacement} before {shutdown_text} — after "
            f"that date requests to {model} fail. --fix never changes "
            "model strings; change it yourself and test the new model.",
            context,
        )
    return Finding(
        "api", f"{vendor} model" if vendor else "AI model", model, source,
        None, False,
        f"No shutdown date for {model} in the embedded table — check "
        f"the vendor's deprecations page "
        f"({'platform.openai.com/docs/deprecations' if vendor == 'OpenAI' else 'docs.anthropic.com/en/docs/resources/model-deprecations' if vendor == 'Anthropic' else 'ai.google.dev/gemini-api/docs/changelog' if vendor == 'Google Gemini' else 'the vendor docs'}).",
        "No shutdown announced for this model in the embedded table; "
        "check the vendor's deprecations page before relying on it.",
        context,
    )


def _header_finding(header, version, source):
    """One finding for a pinned API version header."""
    key = header.lower()
    if key == "x-github-api-version":
        entry = GITHUB_API_VERSIONS.get(version)
        if entry is not None:
            shutdown_text, replacement = entry
            if shutdown_text is None:
                return Finding(
                    "api", "GitHub API", version, source, None, True,
                    "GitHub API version 2026-03-10 is current; no end of "
                    "support is scheduled (GitHub docs, API versions page).",
                    "Current version — no action needed.",
                    f"header {header}",
                )
            shutdown = parse_date(shutdown_text)
            return Finding(
                "api", "GitHub API", version, source, shutdown, True,
                f"GitHub API version {version} is supported until "
                f"{shutdown_text} (GitHub docs, API versions page).",
                f"Move to API version {replacement} before "
                f"{shutdown_text}. --fix never changes API versions.",
                f"header {header}",
            )
        return Finding(
            "api", "GitHub API", version, source, None, False,
            f"No support window recorded for GitHub API version "
            f"{version} — check docs.github.com/rest/overview/api-versions.",
            "Check the GitHub API versions page for this version's "
            "support window.",
            f"header {header}",
        )
    if key == "anthropic-version":
        return Finding(
            "api", "Anthropic API", version, source, None, True,
            "Anthropic API version 2023-06-01 is the current version; "
            "no retirement has been announced.",
            "Current version — no action needed.",
            f"header {header}",
        )
    # Stripe: no removal date exists. Stripe supports old API
    # versions indefinitely for existing integrations; new majors
    # arrive twice a year and are opt-in.
    return Finding(
        "api", "Stripe API", version, source, None, False,
        "Stripe publishes no removal date for API versions — old "
        "versions keep working for existing integrations. Check the "
        "Stripe API changelog before upgrading to a new major.",
        "No shutdown to plan for; review the Stripe API changelog "
        "when you next touch payments.",
        f"header {header}",
    )


def _scan_text_for_apis(text, rel, findings, seen):
    """Scan one file's text for model strings and version headers."""
    for match in _MODEL_ASSIGN_RE.finditer(text):
        model = match.group(1)
        if _model_vendor(model) is None or not _looks_like_model(model):
            continue
        key = ("model", model, rel)
        if key in seen:
            continue
        seen.add(key)
        findings.append(_model_finding(model, rel, "model assignment"))
    for match in _MODEL_RE.finditer(text):
        model = match.group(1)
        if _model_vendor(model) is None or not _looks_like_model(model):
            continue
        key = ("model", model, rel)
        if key in seen:
            continue
        seen.add(key)
        findings.append(_model_finding(model, rel, "model string"))
    for match in _HEADER_RE.finditer(text):
        header, version = match.group(1), match.group(2)
        key = ("header", header.lower(), version, rel)
        if key in seen:
            continue
        seen.add(key)
        findings.append(_header_finding(header, version, rel))


def detect_apis(root, findings, skipped):
    """Scan source files for AI model strings and API version headers.

    Walks the repo (skipping test/example/fixture dirs and vendored
    trees). One finding per (model, file) — the same model used in
    ten files is ten findings, because each call site has to migrate.

    A file that carries the marker `repo-time-machine: no-api-scan`
    is skipped from this scan and listed in `skipped`: it is a data
    table of model ids and header examples, not code that *calls*
    an API. Any repo can opt a data file out the same way.
    """
    root = Path(root)
    seen = set()
    marker = "repo-time-machine: no-api-scan"
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in _SKIP_DIRS for part in rel_parts[:-1]):
            continue
        if path.suffix in _CODE_EXTS or path.name in _ENV_NAMES:
            text = _read_text(path)
            if text is None:
                continue
            rel = str(path.relative_to(root))
            if marker in text.lower():
                skipped.append(f"{rel} (opted out of API scan: data table)")
                continue
            _scan_text_for_apis(text, rel, findings, seen)


# ---------------------------------------------------------------------------
# Frameworks with a published lifecycle.
# ---------------------------------------------------------------------------

def _version_cycle(spec, parts=2):
    """First version number in a spec, cut to `parts` components.

    "==4.2.5" -> "4.2"; "^17.3.0" -> "17" (parts=1); ">=8.1" -> "8.1".
    Returns None when the spec has no number at all.
    """
    match = re.search(r"(\d+(?:\.\d+){0,2})", str(spec))
    if not match:
        return None
    return ".".join(match.group(1).split(".")[:parts])


def _framework_finding(product, display, cycle, current, source, target):
    eol, note, known = lookup(product, cycle)
    if eol is not None:
        action = (f"Upgrade to {target} before {eol} — after that date "
                  f"the vendor stops shipping fixes for {display} {cycle}. "
                  "--fix never changes framework versions.")
    elif known:
        action = (f"{display} {cycle} is still supported; check the next "
                  f"release schedule.")
    else:
        action = (f"Check the {display} release schedule at "
                  f"endoflife.date/{product}.")
    return Finding("framework", display, str(cycle), source, eol, known,
                   note, action, f"declared as {current}")


def detect_frameworks(root, findings, skipped):
    """Framework findings from the dependencies already detected.

    Runs after the manifest detectors: it reads the dependency
    findings (Django, laravel/framework, rails, @angular/core) and
    adds one dated framework finding per framework. The dependency
    finding itself stays untouched (it is the OSV-checked one).
    """
    by_dep = {}
    for finding in findings:
        if finding.kind != "dependency":
            continue
        by_dep.setdefault(finding.name.lower(), finding)

    def _from_dep(names, product, display, parts, target):
        for name in names:
            dep = by_dep.get(name.lower())
            if dep is None:
                continue
            cycle = _version_cycle(dep.current, parts)
            if cycle is None:
                skipped.append(f"{display}: version in {dep.source} "
                               "has no number, cannot date it")
                return
            findings.append(_framework_finding(
                product, display, cycle, dep.current, dep.source, target))
            return

    _from_dep(["django"], "django", "Django", 2, "Django 5.2 LTS")
    _from_dep(["laravel/framework"], "laravel", "Laravel", 1, "Laravel 13")
    _from_dep(["rails"], "rails", "Rails", 2, "Rails 8.1")
    _from_dep(["@angular/core"], "angular", "Angular", 1, "Angular 22")
    # PHP is not here: detect_composer() already adds it as a dated
    # runtime finding (its lifecycle is published), so there is
    # nothing else to date.


def detect_composer(root, findings, skipped):
    """composer.json: PHP version + dependency list (Packagist).

    PHP itself gets a runtime finding (its lifecycle is published);
    laravel/framework and other packages become dependency findings
    with ecosystem "Packagist", so OSV.dev checks the exact ones.
    composer.lock is not parsed yet — see the README limitation.
    """
    path = root / "composer.json"
    data = _read_json(path)
    if data is None:
        if path.exists():
            skipped.append("composer.json (unreadable JSON)")
        return
    require = data.get("require") or {}
    require_dev = data.get("require-dev") or {}
    php_spec = require.get("php")
    if php_spec:
        cycle = _version_cycle(php_spec, 2)
        if cycle is not None:
            eol, note, known = lookup("php", cycle)
            if eol is not None:
                action = (f"Upgrade to PHP 8.5 (security support to "
                          f"2029-12-31) before {eol}.")
            elif known:
                action = "Still supported; check the PHP release schedule."
            else:
                action = "Check the PHP release schedule at endoflife.date/php."
            findings.append(Finding(
                "runtime", "PHP", str(cycle), "composer.json", eol, known,
                note, action, f"php {php_spec}"))
    for section in (require, require_dev):
        for name, spec in sorted(section.items()):
            if name == "php":
                continue
            exact = None
            match = re.match(r"^v?(\d+\.\d+\.\d+)$", str(spec).strip())
            if match:
                exact = match.group(1)
            findings.append(_dep_finding(
                name, str(spec), "composer.json", "Packagist",
                "composer require" if section is require else "composer require-dev",
                exact_version=exact or "",
            ))
