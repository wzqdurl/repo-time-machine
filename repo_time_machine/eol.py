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

JAVA_EOL = {
    # endoflife.date/api/oracle-jdk.json, fetched 2026-12-07.
    # Oracle JDK (the reference distribution). Other distributions
    # (Temurin, Corretto) follow the same upstream EOL for LTS lines.
    "8": ("2022-03-31", "Oracle JDK 8 ended 2022-03-31."),
    "11": ("2023-09-30", "Oracle JDK 11 ended 2023-09-30."),
    "17": ("2026-09-30", "Oracle JDK 17 (LTS) ends 2026-09-30."),
    "21": ("2028-09-30", "Oracle JDK 21 (LTS) ends 2028-09-30."),
    "23": ("2025-03-18", "Oracle JDK 23 (non-LTS) ended 2025-03-18."),
    "24": ("2025-09-16", "Oracle JDK 24 (non-LTS) ended 2025-09-16."),
    "25": ("2030-09-30", "Oracle JDK 25 (LTS) ends 2030-09-30."),
}

DOTNET_EOL = {
    # endoflife.date/api/dotnetcore.json, fetched 2026-12-07.
    "5": ("2022-05-10", ".NET 5 ended 2022-05-10."),
    "6": ("2024-11-12", ".NET 6 (LTS) ended 2024-11-12."),
    "7": ("2024-05-14", ".NET 7 ended 2024-05-14."),
    "8": ("2026-11-10", ".NET 8 (LTS) ends 2026-11-10."),
    "9": ("2026-11-10", ".NET 9 ends 2026-11-10."),
    "10": ("2028-11-14", ".NET 10 (LTS) ends 2028-11-14."),
}

POSTGRES_EOL = {
    # endoflife.date/api/postgresql.json, fetched 2026-12-07.
    # PostgreSQL gives each major 5 years of support.
    "12": ("2024-11-21", "PostgreSQL 12 ended 2024-11-21."),
    "13": ("2025-11-13", "PostgreSQL 13 ended 2025-11-13."),
    "14": ("2026-11-12", "PostgreSQL 14 ends 2026-11-12."),
    "15": ("2027-11-11", "PostgreSQL 15 ends 2027-11-11."),
    "16": ("2028-11-09", "PostgreSQL 16 ends 2028-11-09."),
    "17": ("2029-11-08", "PostgreSQL 17 ends 2029-11-08."),
    "18": ("2030-11-14", "PostgreSQL 18 ends 2030-11-14."),
    "19": ("2031-11-19", "PostgreSQL 19 ends 2031-11-19."),
}

MYSQL_EOL = {
    # endoflife.date/api/mysql.json, fetched 2026-12-07.
    "8.0": ("2026-04-30", "MySQL 8.0 ends 2026-04-30."),
    "8.4": ("2032-04-30", "MySQL 8.4 (LTS) ends 2032-04-30."),
}

REDIS_EOL = {
    # endoflife.date/api/redis.json, fetched 2026-12-07.
    "6.2": ("2027-04-01", "Redis 6.2 ends 2027-04-01."),
    "7.0": ("2024-07-29", "Redis 7.0 ended 2024-07-29."),
    "7.2": ("2029-12-01", "Redis 7.2 ends 2029-12-01."),
    "7.4": ("2029-12-01", "Redis 7.4 ends 2029-12-01."),
    "8.0": ("2026-12-01", "Redis 8.0 ends 2026-12-01."),
    "8.2": ("2030-09-01", "Redis 8.2 ends 2030-09-01."),
}

NGINX_EOL = {
    # endoflife.date/api/nginx.json, fetched 2026-12-07.
    # Stable branches only. Mainline releases (1.25, 1.27, 1.29)
    # are superseded by the next release, so they are not listed
    # as stable cycles — they come back as unknown, not guessed.
    "1.24": ("2024-04-23", "nginx 1.24 (stable) ended 2024-04-23."),
    "1.26": ("2025-04-23", "nginx 1.26 (stable) ended 2025-04-23."),
    "1.28": ("2026-04-14", "nginx 1.28 (stable) ends 2026-04-14."),
}

DJANGO_EOL = {
    # endoflife.date/api/django.json, fetched 2026-12-07.
    # Dates are end of extended support (the "eol" field); mainstream
    # support ends earlier (the "support" field).
    "3.2": ("2024-04-01", "Django 3.2 LTS extended support ended 2024-04-01."),
    "4.0": ("2023-04-01", "Django 4.0 extended support ended 2023-04-01."),
    "4.1": ("2023-12-01", "Django 4.1 extended support ended 2023-12-01."),
    "4.2": ("2026-04-07", "Django 4.2 LTS extended support ends 2026-04-07."),
    "5.0": ("2025-04-02", "Django 5.0 extended support ended 2025-04-02."),
    "5.1": ("2025-12-03", "Django 5.1 extended support ended 2025-12-03."),
    "5.2": ("2028-04-30", "Django 5.2 LTS extended support ends 2028-04-30."),
    "6.0": ("2027-04-30", "Django 6.0 extended support ends 2027-04-30."),
    "6.1": ("2027-12-31", "Django 6.1 extended support ends 2027-12-31."),
}

LARAVEL_EOL = {
    # endoflife.date/api/laravel.json, fetched 2026-12-07.
    "5.5": ("2020-08-30", "Laravel 5.5 LTS ended 2020-08-30."),
    "5.8": ("2020-02-26", "Laravel 5.8 ended 2020-02-26."),
    "6": ("2022-09-06", "Laravel 6 LTS ended 2022-09-06."),
    "7": ("2021-03-03", "Laravel 7 ended 2021-03-03."),
    "8": ("2023-01-24", "Laravel 8 ended 2023-01-24."),
    "9": ("2024-02-06", "Laravel 9 ended 2024-02-06."),
    "10": ("2025-02-04", "Laravel 10 ended 2025-02-04."),
    "11": ("2026-03-12", "Laravel 11 ended 2026-03-12."),
    "12": ("2027-02-24", "Laravel 12 ends 2027-02-24."),
    "13": ("2028-03-17", "Laravel 13 ends 2028-03-17."),
}

RAILS_EOL = {
    # endoflife.date/api/rails.json, fetched 2026-12-07.
    "5.0": ("2018-04-09", "Rails 5.0 ended 2018-04-09."),
    "5.1": ("2019-08-25", "Rails 5.1 ended 2019-08-25."),
    "5.2": ("2022-06-01", "Rails 5.2 ended 2022-06-01."),
    "6.0": ("2023-06-01", "Rails 6.0 ended 2023-06-01."),
    "6.1": ("2024-10-01", "Rails 6.1 ended 2024-10-01."),
    "7.0": ("2025-04-01", "Rails 7.0 ended 2025-04-01."),
    "7.1": ("2025-10-01", "Rails 7.1 ended 2025-10-01."),
    "7.2": ("2026-08-09", "Rails 7.2 ends 2026-08-09."),
    "8.0": ("2026-11-07", "Rails 8.0 ends 2026-11-07."),
    "8.1": ("2027-10-10", "Rails 8.1 ends 2027-10-10."),
}

ANGULAR_EOL = {
    # endoflife.date/api/angular.json, fetched 2026-12-07.
    # Dates are end of extended support (the "eol" field); active
    # support ends earlier (the "support" field).
    "9": ("2021-08-06", "Angular 9 extended support ended 2021-08-06."),
    "10": ("2021-12-24", "Angular 10 extended support ended 2021-12-24."),
    "11": ("2022-05-11", "Angular 11 extended support ended 2022-05-11."),
    "12": ("2022-11-12", "Angular 12 extended support ended 2022-11-12."),
    "13": ("2023-05-04", "Angular 13 extended support ended 2023-05-04."),
    "14": ("2023-11-18", "Angular 14 extended support ended 2023-11-18."),
    "15": ("2024-05-18", "Angular 15 extended support ended 2024-05-18."),
    "16": ("2024-11-08", "Angular 16 extended support ended 2024-11-08."),
    "17": ("2025-05-15", "Angular 17 extended support ended 2025-05-15."),
    "18": ("2025-11-21", "Angular 18 extended support ended 2025-11-21."),
    "19": ("2026-05-19", "Angular 19 extended support ended 2026-05-19."),
    "20": ("2026-11-28", "Angular 20 extended support ended 2026-11-28."),
    "21": ("2027-06-30", "Angular 21 extended support ends 2027-06-30."),
    "22": ("2028-06-30", "Angular 22 extended support ends 2028-06-30."),
}

PHP_EOL = {
    # endoflife.date/api/php.json, fetched 2026-12-07.
    # Dates are end of security support (the "eol" field); active
    # support ends earlier (the "support" field).
    "7.4": ("2022-11-28", "PHP 7.4 security support ended 2022-11-28."),
    "8.0": ("2023-11-26", "PHP 8.0 security support ended 2023-11-26."),
    "8.1": ("2025-12-31", "PHP 8.1 security support ended 2025-12-31."),
    "8.2": ("2026-12-31", "PHP 8.2 security support ends 2026-12-31."),
    "8.3": ("2027-12-31", "PHP 8.3 security support ends 2027-12-31."),
    "8.4": ("2028-12-31", "PHP 8.4 security support ends 2028-12-31."),
    "8.5": ("2029-12-31", "PHP 8.5 security support ends 2029-12-31."),
    "8.6": ("2030-12-31", "PHP 8.6 security support ends 2030-12-31."),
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
    "java": JAVA_EOL,
    "dotnet": DOTNET_EOL,
    "postgres": POSTGRES_EOL,
    "mysql": MYSQL_EOL,
    "redis": REDIS_EOL,
    "nginx": NGINX_EOL,
    "django": DJANGO_EOL,
    "laravel": LARAVEL_EOL,
    "rails": RAILS_EOL,
    "angular": ANGULAR_EOL,
    "php": PHP_EOL,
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


def refresh_from_live(products=("nodejs", "python", "go", "ubuntu", "ruby",
                                "oracle-jdk", "dotnetcore", "postgresql",
                                "mysql", "redis", "nginx", "django",
                                "laravel", "rails", "angular", "php"), timeout=5):
    """Fetch live tables and merge them over the embedded ones.

    Returns a dict {product: {cycle: (date, note, known)}}. On any
    failure for a product, the embedded table for that product is used.
    """
    mapping = {"nodejs": "node", "python": "python", "go": "go",
               "ubuntu": "ubuntu", "ruby": "ruby", "oracle-jdk": "java",
               "dotnetcore": "dotnet", "postgresql": "postgres",
               "mysql": "mysql", "redis": "redis", "nginx": "nginx",
               "django": "django", "laravel": "laravel", "rails": "rails",
               "angular": "angular", "php": "php"}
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
