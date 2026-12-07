"""Embedded end-of-life data.

Every date in this file was verified against endoflife.date or the
vendor's own lifecycle page on 2026-12-05. See SOURCES.md.

Rule of this project: if a date is not in here and cannot be fetched
live from endoflife.date, the finding is reported as
"unknown - verify" instead of inventing a date.

Go is a special case: Go only supports the two most recent major
releases, so a supported Go release has no fixed EOL date - it ends
when the next release ships. Those are marked unknown with a note.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import date

# ---------------------------------------------------------------------------
# Embedded tables: {cycle: (eol_date, note)}
# eol_date is a "YYYY-MM-DD" string, or None when the cycle is still
# supported with no fixed EOL date (Go) or the date is month-only.
# ---------------------------------------------------------------------------

NODE_EOL = {
    # endoflife.date/api/nodejs.json, fetched 2026-12-05
    "18": ("2025-04-30", "Node 18 LTS ended 2025-04-30."),
    "20": ("2026-04-30", "Node 20 LTS ends 2026-04-30."),
    "22": ("2027-04-30", "Node 22 LTS ends 2027-04-30."),
    "24": ("2028-04-30", "Node 24 LTS ends 2028-04-30."),
    "26": ("2029-04-30", "Node 26 LTS ends 2029-04-30."),
    "16": ("2023-09-11", "Node 16 LTS ended 2023-09-11."),
    "14": ("2023-04-30", "Node 14 LTS ended 2023-04-30."),
    "21": ("2024-06-01", "Node 21 (non-LTS) ended 2024-06-01."),
    "23": ("2025-06-01", "Node 23 (non-LTS) ended 2025-06-01."),
    "25": ("2026-06-01", "Node 25 (non-LTS) ends 2026-06-01."),
}

PYTHON_EOL = {
    # endoflife.date/api/python.json, fetched 2026-12-05 (PEP dates)
    "3.8": ("2024-10-07", "Python 3.8 ended 2024-10-07 (PEP 569)."),
    "3.9": ("2025-10-31", "Python 3.9 ended 2025-10-31 (PEP 596)."),
    "3.10": ("2026-10-01", "Python 3.10 ends 2026-10-01 (PEP 619)."),
    "3.11": ("2027-10-31", "Python 3.11 ends 2027-10-31 (PEP 664)."),
    "3.12": ("2028-10-31", "Python 3.12 ends 2028-10-31 (PEP 693)."),
    "3.13": ("2029-10-31", "Python 3.13 ends 2029-10-31 (PEP 719)."),
    "3.14": ("2030-10-31", "Python 3.14 ends 2030-10-31 (PEP 745)."),
    "3.15": ("2031-10-31", "Python 3.15 ends 2031-10-31 (PEP 790)."),
}

GO_EOL = {
    # endoflife.date/api/go.json, fetched 2026-12-05.
    # Go supports only the two latest releases; EOL is the next
    # release date, which is not fixed in advance.
    "1.21": ("2024-08-13", "Go 1.21 support ended when 1.23 shipped (2024-08-13)."),
    "1.22": ("2025-02-11", "Go 1.22 support ended when 1.24 shipped (2025-02-11)."),
    "1.23": ("2025-08-12", "Go 1.23 support ended when 1.25 shipped (2025-08-12)."),
    "1.24": ("2026-02-10", "Go 1.24 support ended when 1.26 shipped (2026-02-10)."),
    "1.25": ("2026-08-19", "Go 1.25 support ended when 1.27 shipped (2026-08-19)."),
    "1.26": (None, "Go 1.26 is still supported. Go supports only the two latest releases; its EOL is the next Go release, date not fixed - verify at go.dev."),
    "1.27": (None, "Go 1.27 is still supported. Go supports only the two latest releases; its EOL is the next Go release, date not fixed - verify at go.dev."),
}

RUBY_EOL = {
    # endoflife.date/api/ruby.json, fetched 2026-12-07.
    # Ruby releases are supported for 3 years + 3 months after release.
    "2.7": ("2023-03-31", "Ruby 2.7 ended 2023-03-31."),
    "3.0": ("2024-04-23", "Ruby 3.0 ended 2024-04-23."),
    "3.1": ("2025-03-26", "Ruby 3.1 ended 2025-03-26."),
    "3.2": ("2026-03-31", "Ruby 3.2 ends 2026-03-31."),
    "3.3": ("2027-03-31", "Ruby 3.3 ends 2027-03-31."),
    "3.4": ("2028-03-31", "Ruby 3.4 ends 2028-03-31."),
    "4.0": ("2029-03-31", "Ruby 4.0 ends 2029-03-31."),
}

UBUNTU_EOL = {
    # endoflife.date/api/ubuntu.json, fetched 2026-12-05.
    # Dates are end of standard support (not Ubuntu Pro ESM).
    "20.04": ("2025-05-31", "Ubuntu 20.04 LTS standard support ended 2025-05-31 (ESM to 2030-04-23 via Ubuntu Pro)."),
    "22.04": ("2027-06-01", "Ubuntu 22.04 LTS standard support ends 2027-06-01 (ESM to 2032-04-21 via Ubuntu Pro)."),
    "24.04": ("2029-05-31", "Ubuntu 24.04 LTS standard support ends 2029-05-31 (ESM to 2034-04-25 via Ubuntu Pro)."),
    "26.04": ("2031-05-29", "Ubuntu 26.04 LTS standard support ends 2031-05-29 (ESM to 2036-04-23 via Ubuntu Pro)."),
}

# GitHub Actions / runner retirements.
# These are *retirement* dates (the runtime is removed from runners),
# not vendor EOL dates. Sources: GitHub changelog 2023-09-22 and
# 2024-03-07, the GitHub Actions runner retirement notices
# summarised at versyka.com/github-actions-deprecations (checked
# 2026-12-05), and the upstream release pages, verified 2026-12-05
# via api.github.com/repos/actions/{checkout,setup-node,setup-python,
# setup-go,cache,upload-artifact}/releases (see SOURCES.md).
# Current majors ARE recorded here, with eol=None and known=True:
# a current major has no retirement date, so the report says so
# instead of guessing one. The verified current majors are also
# the --fix targets (ACTION_FIX_TARGETS below).
# {action: {major: (retired_date, note)}}
ACTIONS_EOL = {
    "actions/checkout": {
        "2": ("2023-08-14", "actions/checkout v2 runs on Node 12, removed from runners 2023-08-14."),
        "3": ("2024-11-12", "actions/checkout v3 runs on Node 16, removed from runners 2024-11-12."),
        "4": ("2026-09-23", "actions/checkout v4 runs on Node 20; Node 20 was removed from runners 2026-09-23."),
        "5": (None, "actions/checkout v5 runs on Node 24 (v5.0.0, 2025-08-11); the current major is v7."),
        "6": (None, "actions/checkout v6 runs on Node 24 (v6.0.0, 2025-11-20); the current major is v7."),
        "7": (None, "actions/checkout v7 is the current major (v7.0.0, 2026-06-18; v7.0.1, 2026-07-20); runs on Node 24."),
    },
    "actions/setup-node": {
        "1": ("2023-08-14", "actions/setup-node v1 runs on Node 12, removed 2023-08-14."),
        "2": ("2023-08-14", "actions/setup-node v2 runs on Node 12, removed 2023-08-14."),
        "3": ("2024-11-12", "actions/setup-node v3 runs on Node 16, removed 2024-11-12."),
        "4": ("2026-09-23", "actions/setup-node v4 runs on Node 20; Node 20 was removed from runners 2026-09-23."),
        "5": (None, "actions/setup-node v5 runs on Node 24 (v5.0.0, 2025-09-04); the current major is v7."),
        "6": (None, "actions/setup-node v6 runs on Node 24 (v6.0.0, 2025-10-14); the current major is v7."),
        "7": (None, "actions/setup-node v7 is the current major (v7.0.0, 2026-07-14; v7.1.0, 2026-10-08; v7.2.0, 2026-12-02); runs on Node 24."),
    },
    "actions/setup-python": {
        "3": ("2024-11-12", "actions/setup-python v3 runs on Node 16, removed 2024-11-12."),
        "4": ("2024-11-12", "actions/setup-python v4 runs on Node 16, removed 2024-11-12."),
        "5": ("2026-09-23", "actions/setup-python v5 runs on Node 20; Node 20 was removed from runners 2026-09-23."),
        "6": (None, "actions/setup-python v6 runs on Node 24 (v6.0.0, 2025-09-04); the current major is v7."),
        "7": (None, "actions/setup-python v7 is the current major (v7.0.0, 2026-07-20; v7.1.0, 2026-10-22); runs on Node 24."),
    },
    "actions/setup-go": {
        "4": ("2024-11-12", "actions/setup-go v4 runs on Node 16, removed 2024-11-12."),
        "5": ("2026-09-23", "actions/setup-go v5 runs on Node 20; Node 20 was removed from runners 2026-09-23."),
        "6": (None, "actions/setup-go v6 runs on Node 24 (v6.0.0, 2025-09-04); the current major is v7."),
        "7": (None, "actions/setup-go v7 is the current major (v7.0.0, 2026-07-16; v7.1.0, 2026-11-17); runs on Node 24."),
    },
    "actions/cache": {
        "3": ("2024-11-12", "actions/cache v3 runs on Node 16, removed 2024-11-12."),
        "5": (None, "actions/cache v5 (v5.1.0, 2026-06-26); the current major is v6."),
        "6": (None, "actions/cache v6 is the current major (v6.0.0, 2026-06-23; v6.1.0, 2026-06-26); runs on Node 24."),
    },
    "actions/upload-artifact": {
        "3": (None, "actions/upload-artifact v3 backend was retired; uploads fail. Verify at github.com/actions/upload-artifact."),
        "4": ("2026-09-23", "actions/upload-artifact v4 runs on Node 20; Node 20 was removed from runners 2026-09-23."),
        "7": (None, "actions/upload-artifact v7 is the current major (v7.0.2, 2026-10-07); runs on Node 24."),
    },
}

# Fix targets: the verified current major each expired action moves
# to. Only actions whose current major was verified from the
# upstream releases page (2026-12-05, see SOURCES.md) are listed.
# Anything not listed here is never auto-fixed.
ACTION_FIX_TARGETS = {
    "actions/checkout": "7",
    "actions/setup-node": "7",
    "actions/setup-python": "7",
    "actions/setup-go": "7",
    "actions/cache": "6",
    "actions/upload-artifact": "7",
}

NODE_FIX_TARGET = "24"       # LTS until 2028-04-30
PYTHON_FIX_TARGET = "3.13"   # EOL 2029-10-31
UBUNTU_FIX_TARGET = "24.04"  # LTS, standard support to 2029-05-31


def fix_target_for_action(action):
    """Verified current major for an action, or None if not listed."""
    return ACTION_FIX_TARGETS.get(action)

# GitHub-hosted runner image retirements (runs-on labels).
RUNNER_EOL = {
    # versyka.com/github-actions-deprecations, checked 2026-12-05.
    "ubuntu-22.04": ("2027-04-17", "GitHub-hosted ubuntu-22.04 runner retires 2027-04-17; move to ubuntu-24.04."),
}

TABLES = {
    "node": NODE_EOL,
    "python": PYTHON_EOL,
    "go": GO_EOL,
    "ubuntu": UBUNTU_EOL,
    "ruby": RUBY_EOL,
}


def parse_date(text):
    """Parse YYYY-MM-DD into a date, or return None."""
    if not text:
        return None
    try:
        year, month, day = (int(part) for part in text.split("-"))
        return date(year, month, day)
    except (ValueError, TypeError):
        return None


def lookup(product, cycle):
    """Return (eol_date_or_None, note, known_bool) for a product cycle.

    known=False means: no date in the embedded table - do not guess.
    """
    table = TABLES.get(product, {})
    entry = table.get(str(cycle))
    if entry is None:
        return None, f"No EOL date for {product} {cycle} in the embedded table - verify upstream.", False
    eol_text, note = entry
    return parse_date(eol_text), note, True


def lookup_action(action, major):
    """Return (retired_date_or_None, note, known_bool) for an action major."""
    table = ACTIONS_EOL.get(action, {})
    entry = table.get(str(major))
    if entry is None:
        return None, f"No retirement date recorded for {action} v{major} - verify the action's releases.", False
    retired_text, note = entry
    return parse_date(retired_text), note, True


def live_fetch(product, timeout=5):
    """Try endoflife.date for one product. Returns a dict or None.

    Never raises: any network or parse failure returns None and the
    caller falls back to the embedded table.
    """
    url = f"https://endoflife.date/api/{product}.json"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "repo-time-machine/0.1"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        result = {}
        for row in data:
            cycle = str(row.get("cycle"))
            eol = row.get("eol")
            if isinstance(eol, str):
                result[cycle] = (eol, f"Live from endoflife.date: {product} {cycle} EOL {eol}.")
            elif eol is False:
                result[cycle] = (None, f"Live from endoflife.date: {product} {cycle} is still supported.")
        return result
    except Exception:
        return None


def refresh_from_live(products=("nodejs", "python", "go", "ubuntu", "ruby"), timeout=5):
    """Fetch live tables and merge them over the embedded ones.

    Returns a dict {product: {cycle: (date, note, known)}}. On any
    failure for a product, the embedded table for that product is used.
    """
    mapping = {"nodejs": "node", "python": "python", "go": "go", "ubuntu": "ubuntu", "ruby": "ruby"}
    merged = {}
    for api_name in products:
        product = mapping[api_name]
        embedded = TABLES[product]
        live = live_fetch(api_name, timeout=timeout)
        table = {}
        for cycle, (eol_text, note) in embedded.items():
            table[cycle] = (parse_date(eol_text), note, True)
        if live:
            for cycle, (eol_text, note) in live.items():
                table[cycle] = (parse_date(eol_text), note, True)
        merged[product] = table
    return merged
