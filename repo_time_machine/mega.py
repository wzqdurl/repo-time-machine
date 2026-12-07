"""Mega audit (v5): take the repo years into the future, as if it were
in production, and simulate users hitting it.

The question this answers, directly, for every risk:
  "this breaks in X days/months"  and
  "this breaks when you reach Y users / Z requests per second".

Two independent break dimensions, each with a documented formula
(see ASSUMPTIONS in the report — nothing here is invented silently):

  TIME break (real data): the EOL / retirement date from the embedded
  table (endoflife.date / vendor pages, SOURCES.md). If no date is
  known, the item is marked "cannot project" — never guessed.

  LOAD break (model): traffic grows with users, so the user count at
  which a component's capacity ceiling is hit is derived from the
  simulation parameters:
    rps(t)    = rps0 * (1 + growth) ** t          (traffic grows with users)
    users(t)  = users0 * (1 + growth) ** t
    data(t)   = data0 * (1 + data_growth) ** t
  Runtime / base-image: the app runtime serves the traffic. Past the
  configured single-stack capacity (rps_capacity) you must scale out,
  and scaling an EOL runtime means running *more* unpatched instances,
  so the safe ceiling is the current capacity:
    users_load = users0 * (rps_capacity / rps0)
  Actions / runners (CI): builds per day grow with users,
  builds(t) = builds0 * (1 + growth) ** t, so:
    users_load = users0 * (ci_capacity / builds0)
  The date a user count is reached comes from inverting users(t):
    t_years = ln(users_load / users0) / ln(1 + growth)
  With growth == 0 traffic never grows, so a load break is "never"
  at current growth — reported as such, not as a number.

Failure probability (a MODEL, labelled as one in the report):
  p_fail(t) = min(0.5, 0.001 + 0.02 * expired_runtimes(t)
                        + 0.01 * expired_actions(t)
                        + 0.03 * expired_apis(t)
                        + 0.04 * critical_cves + 0.02 * high_cves
                        + 0.005 * medium_cves + 0.005 * unknown_cves)
  i.e. a small baseline plus a step up for every expired runtime or
  action — and a bigger step for every open CVE (real OSV data, not
  a guess: a critical CVE weighs twice an expired runtime). An
  expired API model or framework weighs more than an expired
  runtime (0.03): a retired model does not degrade, it stops
  answering — every call to it fails. CVE counts are fixed at scan
  time (they do not expire, they stay open until the dependency is
  upgraded). A seeded RNG jitters it +/-10% per persona-year so the
  simulation is reproducible with --seed.

Cost model (also a model, with its rates in the report): migration
hours by kind, a late multiplier that grows with years expired at
migration time, and 0.5 incidents/year per expired item at 24
engineer-hours each.

Standard library only. Deterministic for a fixed seed.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from .report import display_name, risk_for

__version__ = "0.7.0"

HORIZONS = (1, 2, 3, 5)

# Engineer-hours to migrate one item on time, by kind.
MIGRATION_HOURS = {
    "runtime": 16,
    "base-image": 4,
    "action": 2,
    "runner": 2,
    "dependency": 8,
    "api": 8,        # change the model/version, re-test the integration
    "framework": 16,  # major framework upgrade, same weight as a runtime
    "service": 4,    # bump the compose image tag, re-test the service
}

# User personas: name, share of traffic, what they do, what breaks
# for them first. Shares sum to 1.0.
PERSONAS = [
    {
        "id": "new_user",
        "name": "New user (sign-up / onboarding)",
        "share": 0.25,
        "pattern": "Signs up, installs the client / SDK, runs the first commands.",
        "breaks_first": "Expired runtimes: the install or first run fails "
                         "(dependency refuses to install on the old runtime, "
                         "or the binary no longer runs).",
    },
    {
        "id": "power_user",
        "name": "Power user (heavy daily use)",
        "share": 0.35,
        "pattern": "Uses the product every day, many requests, relies on it working.",
        "breaks_first": "Load saturation and unpatched runtimes: errors and "
                         "latency grow as traffic passes capacity on an "
                         "unsupported stack.",
    },
    {
        "id": "integrator",
        "name": "Integrator / API consumer",
        "share": 0.25,
        "pattern": "Calls the API from their own system, pins a client version, "
                   "runs CI against it.",
        "breaks_first": "Expired Actions / runners: CI breaks first — workflows "
                         "fail on a removed runtime, releases stop shipping.",
    },
    {
        "id": "admin",
        "name": "Admin / operator",
        "share": 0.15,
        "pattern": "Deploys, patches, watches the dashboards, gets paged.",
        "breaks_first": "Unpatched security windows: every expired runtime is "
                         "an incident waiting for a CVE, and the migration "
                         "becomes an emergency instead of a plan.",
    },
]


@dataclass
class MegaParams:
    years: int = 5
    users: int = 10000
    growth: float = 0.35          # users (and traffic) per year, e.g. 0.35 = +35%/yr
    rps: float = 50.0             # requests/second today
    data_gb: float = 20.0         # data stored today, GB
    data_growth: float = 0.5      # data growth per year
    seed: int = 42
    rps_capacity: float = 1000.0  # rps one as-is stack sustains before scale-out
    data_cap_gb: float = 500.0    # GB before a storage-tier migration is needed
    ci_capacity: float = 200.0    # CI builds/day the current setup sustains
    builds_per_day: float = 20.0  # CI builds/day today
    hourly_rate: float = 50.0     # USD per engineer-hour, for cost estimates

    def validate(self):
        if not 1 <= self.years <= 10:
            raise ValueError("--mega-years must be between 1 and 10")
        if self.users <= 0 or self.rps < 0 or self.data_gb < 0:
            raise ValueError("--mega-users/--mega-rps/--mega-data-gb must be positive (rps/data may be 0)")
        if self.growth < 0 or self.data_growth < 0:
            raise ValueError("growth rates must be >= 0")
        if self.rps_capacity <= 0 or self.data_cap_gb <= 0 or self.ci_capacity <= 0:
            raise ValueError("capacity limits must be > 0")
        if self.builds_per_day <= 0:
            raise ValueError("--mega-builds-per-day must be > 0")


def add_years(d, years):
    """as_of + N calendar years (Feb 29 -> Feb 28)."""
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def _years_to_reach_users(users_target, params):
    """Years from now until users(t) reaches users_target, or None if
    it never does at the current growth rate."""
    if params.growth <= 0 or users_target is None or users_target <= params.users:
        return None if users_target is None or params.growth <= 0 else 0.0
    return math.log(users_target / params.users) / math.log1p(params.growth)


def _date_after_years(as_of, years_float):
    if years_float is None:
        return None
    return as_of + timedelta(days=round(years_float * 365.25))


def _fmt_days(days):
    if days is None:
        return "unknown"
    if days < 0:
        return f"{-days} days ago"
    if days == 0:
        return "today"
    return f"{days} days"


def _months(days):
    if days is None:
        return None
    return round(days / 30.44, 1)


def _failure_probability(expired_runtimes, expired_actions,
                         critical_cves=0, high_cves=0, medium_cves=0, unknown_cves=0,
                         expired_apis=0):
    """Model: baseline + a step per expired runtime / action / API,
    plus a bigger step per open CVE (real OSV data: a critical CVE
    weighs twice an expired runtime). Unrated CVEs (no severity
    published, common for Go advisories) count as medium — the hole
    is real, only its rating is missing. An expired API model,
    framework or service weighs 0.03: a retired model does not
    degrade, it stops answering. Capped."""
    return min(0.5, 0.001 + 0.02 * expired_runtimes + 0.01 * expired_actions
               + 0.03 * expired_apis
               + 0.04 * critical_cves + 0.02 * high_cves + 0.005 * medium_cves
               + 0.005 * unknown_cves)


def _late_multiplier(years_expired):
    """Migration gets more expensive the longer it is late:
    1.0x on time, 1.5x one year late, 2.5x two years late, +1.0x/yr after."""
    if years_expired <= 0:
        return 1.0
    return 1.0 + 0.5 * min(years_expired, 1.0) + 1.0 * max(0.0, years_expired - 1.0)


def _break_group_key(finding):
    """Group key for one logical item: same runtime pinned in several
    places is one item, but different actions that happen to share an
    EOL date and a version string are not (checkout v3 vs setup-node v3)."""
    if finding.kind == "base-image":
        base = str(finding.name).split(":")[0]
        runtime = {"node": "Node.js", "python": "Python", "golang": "Go",
                   "go": "Go", "ruby": "Ruby", "ubuntu": "Ubuntu"}.get(base)
        name = runtime or str(finding.name)
    else:
        name = str(finding.name)
    return (finding.eol, name, str(finding.current))


def _dated(findings):
    return [f for f in findings if f.eol_known and f.eol is not None]


def _load_break(finding, params):
    """(users, rps) at which this item breaks under load, or (None, None).

    Runtime / base-image: the runtime serves the traffic; the safe
    ceiling is the current stack capacity (see module docstring).
    Action / runner: CI builds grow with users; the ceiling is CI
    capacity. Dependencies have no EOL and no capacity modelled.
    """
    if finding.kind in ("runtime", "base-image"):
        if params.rps <= 0:
            return None, None
        users_load = params.users * (params.rps_capacity / params.rps)
        return users_load, params.rps_capacity
    if finding.kind in ("action", "runner"):
        users_load = params.users * (params.ci_capacity / params.builds_per_day)
        rps_load = params.rps * (params.ci_capacity / params.builds_per_day)
        return users_load, rps_load
    return None, None


def _vuln_totals_from_findings(findings):
    """Open-CVE counts from the OSV data attached to findings."""
    totals = {"total": 0, "critical": 0, "high": 0, "medium": 0, "low": 0, "unknown": 0}
    for finding in findings:
        for vuln in getattr(finding, "vulns", []) or []:
            totals["total"] += 1
            totals[vuln.get("severity", "unknown")] = totals.get(vuln.get("severity", "unknown"), 0) + 1
    return totals


def run_mega_audit(findings, as_of, params, target_label="", vuln_totals=None):
    """Run the full mega audit. Returns a JSON-serialisable dict.

    vuln_totals: open-CVE counts by severity (from OSV). When None,
    they are counted from the findings' attached OSV data.
    """
    params.validate()
    if vuln_totals is None:
        vuln_totals = _vuln_totals_from_findings(findings)
    # summarize_osv() calls the count "vulns_total"; normalise it.
    vuln_totals = dict(vuln_totals)
    vuln_totals.setdefault("total", vuln_totals.get("vulns_total", 0))
    horizons = [y for y in HORIZONS if y <= params.years]
    if params.years not in horizons:
        horizons.append(params.years)
    horizons = sorted(set(horizons))
    dated = _dated(findings)
    unknown = [f for f in findings if not f.eol_known or f.eol is None]
    rng = random.Random(params.seed)

    # --- Year-by-year timeline -------------------------------------------
    timeline = []
    for idx, year in enumerate(horizons):
        horizon_date = add_years(as_of, year)
        prev_date = add_years(as_of, horizons[idx - 1]) if idx > 0 else as_of
        users_y = params.users * (1 + params.growth) ** year
        rps_y = params.rps * (1 + params.growth) ** year
        data_y = params.data_gb * (1 + params.data_growth) ** year
        expired = [f for f in dated if f.eol <= horizon_date]
        newly = [f for f in dated if prev_date < f.eol <= horizon_date]
        already = [f for f in dated if f.eol <= as_of]
        expired_runtimes = sum(1 for f in expired if f.kind in ("runtime", "base-image"))
        expired_actions = sum(1 for f in expired if f.kind in ("action", "runner"))
        expired_apis = sum(1 for f in expired if f.kind in ("api", "framework", "service"))
        unpatched_days = sum(max(0, (horizon_date - f.eol).days) for f in expired)
        p_fail = _failure_probability(expired_runtimes, expired_actions,
                                      vuln_totals.get("critical", 0),
                                      vuln_totals.get("high", 0),
                                      vuln_totals.get("medium", 0),
                                      vuln_totals.get("unknown", 0),
                                      expired_apis)
        timeline.append({
            "year": year,
            "date": horizon_date.isoformat(),
            "users": round(users_y),
            "rps": round(rps_y, 1),
            "data_gb": round(data_y, 1),
            "expired_total": len(expired),
            "expired_already_before": len(already),
            "newly_expired": [display_name(f) for f in newly],
            "unpatched_days_total": unpatched_days,
            "open_cves": vuln_totals.get("total", 0),
            "critical_cves": vuln_totals.get("critical", 0),
            "failure_probability_per_request": round(p_fail, 4),
            "rps_saturated": rps_y >= params.rps_capacity,
            "data_cap_reached": data_y >= params.data_cap_gb,
            "ci_saturated": (params.builds_per_day * (1 + params.growth) ** year) >= params.ci_capacity,
        })

    # --- Break thresholds, per item --------------------------------------
    # Same runtime pinned in several places is ONE item (like
    # migration_groups): Node 18 in package.json, .nvmrc and the
    # Dockerfile breaks once, not three times.
    grouped = {}
    group_order = []
    for finding in sorted(dated, key=lambda f: f.eol):
        key = _break_group_key(finding)
        if key not in grouped:
            grouped[key] = {"finding": finding, "sources": [], "vulns": []}
            group_order.append(key)
        group = grouped[key]
        if finding.kind == "runtime":
            group["finding"] = finding
        group["vulns"].extend(getattr(finding, "vulns", []) or [])
        if finding.source not in group["sources"]:
            group["sources"].append(finding.source)
    break_table = []
    for key in group_order:
        finding = grouped[key]["finding"]
        sources = ", ".join(grouped[key]["sources"])
        group_vulns = grouped[key]["vulns"]
        cve_counts = {}
        worst = None
        fix_versions = []
        for vuln in group_vulns:
            cve_counts[vuln["severity"]] = cve_counts.get(vuln["severity"], 0) + 1
            order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}
            if worst is None or order.get(vuln["severity"], 4) < order.get(worst, 4):
                worst = vuln["severity"]
            if vuln.get("fixed_version"):
                fix_versions.append(vuln["fixed_version"])
        days_to_break = (finding.eol - as_of).days
        users_load, rps_load = _load_break(finding, params)
        load_years = _years_to_reach_users(users_load, params) if users_load else None
        load_date = _date_after_years(as_of, load_years) if load_years is not None else None
        load_days = (load_date - as_of).days if load_date is not None else None
        # First break: whichever comes first (time or load). An item
        # already past EOL is already broken, on the time dimension.
        if load_days is None:
            first_kind, first_days = "time", days_to_break
        elif days_to_break <= load_days:
            first_kind, first_days = "time", days_to_break
        else:
            first_kind, first_days = "load", load_days
        first_date = as_of + timedelta(days=first_days)
        if first_kind == "load":
            first_users = users_load
            first_rps = rps_load
        else:
            # Users / rps on the day the EOL hits.
            years_to_eol = max(0.0, days_to_break) / 365.25
            first_users = params.users * (1 + params.growth) ** years_to_eol
            first_rps = params.rps * (1 + params.growth) ** years_to_eol
        break_table.append({
            "item": display_name(finding),
            "kind": finding.kind,
            "source": sources,
            "eol": finding.eol.isoformat(),
            "cves": {"total": len(group_vulns), "by_severity": cve_counts,
                     "worst_severity": worst,
                     "fixed_in": sorted(set(fix_versions)) if fix_versions else []},
            "time_break_days": days_to_break,
            "time_break_months": _months(days_to_break),
            "time_break": ("already broken" if days_to_break < 0
                           else f"breaks in {_fmt_days(days_to_break)}"),
            "load_break_users": round(users_load) if users_load else None,
            "load_break_rps": round(rps_load, 1) if rps_load else None,
            "load_break_date": load_date.isoformat() if load_date else None,
            "load_break": ("no load threshold modelled" if users_load is None
                           else ("never at current growth (traffic is flat)"
                                 if load_years is None
                                 else f"breaks at {round(users_load):,} users / {round(rps_load, 1)} rps")),
            "first_break": first_kind,
            "first_break_date": first_date.isoformat(),
            "first_break_days_from_now": first_days,
            "first_break_users": round(first_users),
            "first_break_rps": round(first_rps, 1),
            "how_it_breaks": finding.action,
        })

    # --- First global break point ----------------------------------------
    first_break = None
    if break_table:
        earliest = min(break_table, key=lambda row: row["first_break_days_from_now"])
        first_break = {
            "item": earliest["item"],
            "kind": earliest["kind"],
            "dimension": earliest["first_break"],
            "date": earliest["first_break_date"],
            "days_from_now": earliest["first_break_days_from_now"],
            "months_from_now": _months(earliest["first_break_days_from_now"]),
            "users": earliest["first_break_users"],
            "rps": earliest["first_break_rps"],
            "how_it_breaks": earliest["how_it_breaks"],
        }

    # --- Saturation points (system level) --------------------------------
    def _saturation_years(target_value, base_value, rate):
        if rate <= 0 or base_value <= 0 or target_value <= base_value:
            return None
        return math.log(target_value / base_value) / math.log1p(rate)

    sat_rps_years = _saturation_years(params.rps_capacity, params.rps, params.growth)
    sat_data_years = _saturation_years(params.data_cap_gb, params.data_gb, params.data_growth)
    sat_ci_years = _saturation_years(params.ci_capacity, params.builds_per_day, params.growth)
    saturation = {
        "rps_capacity": {
            "limit_rps": params.rps_capacity,
            "years_from_now": round(sat_rps_years, 2) if sat_rps_years is not None else None,
            "date": _date_after_years(as_of, sat_rps_years).isoformat() if sat_rps_years is not None else None,
            "users_at_saturation": round(params.users * (1 + params.growth) ** sat_rps_years) if sat_rps_years is not None else None,
        },
        "data_cap": {
            "limit_gb": params.data_cap_gb,
            "years_from_now": round(sat_data_years, 2) if sat_data_years is not None else None,
            "date": _date_after_years(as_of, sat_data_years).isoformat() if sat_data_years is not None else None,
            "users_at_saturation": round(params.users * (1 + params.growth) ** sat_data_years) if sat_data_years is not None else None,
        },
        "ci_capacity": {
            "limit_builds_per_day": params.ci_capacity,
            "years_from_now": round(sat_ci_years, 2) if sat_ci_years is not None else None,
            "date": _date_after_years(as_of, sat_ci_years).isoformat() if sat_ci_years is not None else None,
            "users_at_saturation": round(params.users * (1 + params.growth) ** sat_ci_years) if sat_ci_years is not None else None,
        },
    }

    # --- Security windows -------------------------------------------------
    security_windows = []
    seen_security = set()
    for finding in sorted(dated, key=lambda f: f.eol):
        key = _break_group_key(finding)
        if key in seen_security:
            continue  # same logical item, already reported
        seen_security.add(key)
        windows = []
        for year in horizons:
            horizon_date = add_years(as_of, year)
            unpatched = max(0, (horizon_date - finding.eol).days)
            if unpatched > 0:
                severity = ("critical" if unpatched > 365 else
                            "high" if unpatched > 180 else
                            "medium" if unpatched > 30 else "low")
                windows.append({"year": year, "date": horizon_date.isoformat(),
                                "unpatched_days": unpatched, "severity": severity})
        if windows:
            security_windows.append({
                "item": display_name(finding),
                "eol": finding.eol.isoformat(),
                "windows": windows,
                "note": "After EOL the vendor stops shipping security fixes for "
                        "this version — known vulnerabilities in it are not patched.",
            })

    # --- User simulation ---------------------------------------------------
    personas = []
    for persona in PERSONAS:
        years_data = []
        for year in horizons:
            horizon_date = add_years(as_of, year)
            expired = [f for f in dated if f.eol <= horizon_date]
            expired_runtimes = sum(1 for f in expired if f.kind in ("runtime", "base-image"))
            expired_actions = sum(1 for f in expired if f.kind in ("action", "runner"))
            expired_apis = sum(1 for f in expired if f.kind in ("api", "framework", "service"))
            p_fail = _failure_probability(expired_runtimes, expired_actions,
                                          vuln_totals.get("critical", 0),
                                          vuln_totals.get("high", 0),
                                          vuln_totals.get("medium", 0),
                                          vuln_totals.get("unknown", 0),
                                          expired_apis)
            jitter = 1.0 + rng.uniform(-0.1, 0.1)  # seeded: reproducible
            p_fail_j = min(0.5, p_fail * jitter)
            rps_y = params.rps * (1 + params.growth) ** year
            requests_per_day = persona["share"] * rps_y * 86400
            failed_per_day = requests_per_day * p_fail_j
            if failed_per_day < 1:
                impact = "Nothing noticeable: failures stay below 1/day for this persona."
            elif failed_per_day < 100:
                impact = ("Occasional errors: a few failed requests a day — "
                          "support tickets start, trust erodes slowly.")
            elif failed_per_day < 10000:
                impact = ("Visible breakage: hundreds to thousands of failed "
                          "requests a day — users hit errors, onboarding and "
                          "API calls fail in plain sight.")
            else:
                impact = ("Outage-scale breakage: tens of thousands of failed "
                          "requests a day — the product is effectively down "
                          "for this persona.")
            years_data.append({
                "year": year,
                "date": horizon_date.isoformat(),
                "users": round(params.users * (1 + params.growth) ** year),
                "requests_per_day": round(requests_per_day),
                "failure_probability": round(p_fail_j, 4),
                "failed_requests_per_day": round(failed_per_day),
                "impact": impact,
            })
        personas.append({
            "id": persona["id"],
            "name": persona["name"],
            "share_of_traffic": persona["share"],
            "pattern": persona["pattern"],
            "breaks_first": persona["breaks_first"],
            "years": years_data,
        })

    # --- Cost: migrate on time vs late ------------------------------------
    base_hours = sum(MIGRATION_HOURS.get(f.kind, 8) for f in dated)
    on_time = {"hours": base_hours,
               "usd": round(base_hours * params.hourly_rate, 2)}
    late_costs = []
    for year in horizons:
        horizon_date = add_years(as_of, year)
        hours = 0.0
        incidents = 0.0
        for finding in dated:
            years_expired = max(0.0, (horizon_date - finding.eol).days / 365.25)
            hours += MIGRATION_HOURS.get(finding.kind, 8) * _late_multiplier(years_expired)
            incidents += 0.5 * years_expired  # 0.5 incidents/yr per expired item
        incident_hours = incidents * 24
        total_hours = round(hours + incident_hours, 1)
        late_costs.append({
            "year": year,
            "date": horizon_date.isoformat(),
            "migration_hours": round(hours, 1),
            "expected_incidents": round(incidents, 2),
            "incident_hours": round(incident_hours, 1),
            "total_hours": total_hours,
            "usd": round(total_hours * params.hourly_rate, 2),
            "vs_on_time": (round(total_hours / base_hours, 2) if base_hours else None),
        })

    # --- Migration plan, prioritised by first break -----------------------
    plan = []
    for i, row in enumerate(sorted(break_table,
                                   key=lambda r: r["first_break_days_from_now"]), 1):
        plan.append({
            "step": i,
            "item": row["item"],
            "deadline": row["eol"],
            "first_break_date": row["first_break_date"],
            "first_break_dimension": row["first_break"],
            "first_break_users": row["first_break_users"],
            "action": row["how_it_breaks"],
        })

    assumptions = [
        "REAL DATA: every EOL / retirement date comes from the embedded table "
        "(endoflife.date and vendor lifecycle pages, cited in SOURCES.md). "
        "Items with no known date are listed under 'cannot_project' — their "
        "dates were not guessed, and no break threshold is computed for them.",
        f"PROJECTION: users grow {params.growth * 100:.0f}%/year from {params.users:,} "
        f"users; traffic grows at the same rate from {params.rps} rps "
        f"(rps(t) = rps0 * (1+growth)^t). Data grows {params.data_growth * 100:.0f}%/year "
        f"from {params.data_gb} GB.",
        f"PROJECTION: one as-is stack sustains {params.rps_capacity} rps before "
        "scale-out is required (load-test assumption — override with "
        "--mega-rps-capacity). Scaling an EOL runtime means running more "
        "unpatched instances, so the safe ceiling is the current capacity.",
        f"PROJECTION: storage needs a tier migration at {params.data_cap_gb} GB "
        "(--mega-data-cap-gb); CI sustains {params.ci_capacity} builds/day "
        f"from {params.builds_per_day} today, growing with users (--mega-ci-capacity).",
        "MODEL: failure probability per request = min(0.5, 0.001 + 0.02 per "
        "expired runtime + 0.01 per expired action/runner + 0.03 per "
        "expired API model / framework / service). A retired model "
        "weighs more than an expired runtime because it does not "
        "degrade — it stops answering. Not measured — "
        "a model. Seeded RNG jitters it +/-10% per persona-year (seed "
        f"{params.seed}); same seed reproduces the same numbers.",
        "REAL DATA: open CVEs come from OSV.dev for dependencies with an "
        "exact version. They weigh on the failure probability: +0.04 per "
        "critical CVE, +0.02 per high CVE, +0.005 per medium CVE, +0.005 "
        "per unrated CVE (no severity published, common for Go "
        "advisories — the hole is real, only its rating is missing). A "
        "critical CVE weighs twice an expired runtime, because it is a "
        "known hole today, not a future date. CVE counts stay open until "
        "the dependency is upgraded; no CVE is ever assumed fixed.",
        "MODEL: migration costs " + ", ".join(
            f"{k} {v}h" for k, v in MIGRATION_HOURS.items()) +
        " on time; late multiplier 1.0x on time, 1.5x one year late, 2.5x "
        "two years late (+1.0x/year after); 0.5 incidents/year per expired "
        f"item at 24 engineer-hours each; ${params.hourly_rate}/hour.",
        "PROJECTION: beyond the last known EOL date in the table, no future "
        "release cycle is assumed. A runtime that is 'OK' today can still "
        "gain an EOL date later — the table only knows what vendors published.",
    ]

    return {
        "tool": "repo-time-machine",
        "version": __version__,
        "audit": "mega-audit",
        "target": target_label,
        "as_of": as_of.isoformat(),
        "horizon_years": params.years,
        "seed": params.seed,
        "parameters": {
            "users_initial": params.users,
            "growth_per_year": params.growth,
            "rps_initial": params.rps,
            "data_gb_initial": params.data_gb,
            "data_growth_per_year": params.data_growth,
            "rps_capacity": params.rps_capacity,
            "data_cap_gb": params.data_cap_gb,
            "ci_capacity_builds_per_day": params.ci_capacity,
            "builds_per_day_initial": params.builds_per_day,
            "hourly_rate_usd": params.hourly_rate,
        },
        "timeline": timeline,
        "break_table": break_table,
        "first_break": first_break,
        "vulnerabilities": vuln_totals,
        "cannot_project": [
            {"item": display_name(f), "kind": f.kind, "source": f.source,
             "reason": "No EOL date known — verify upstream; no time or load "
                       "break threshold computed."}
            for f in unknown
        ],
        "saturation": saturation,
        "security_windows": security_windows,
        "personas": personas,
        "costs": {"on_time": on_time, "late_by_year": late_costs},
        "migration_plan": plan,
        "assumptions": assumptions,
    }


def render_mega_markdown(audit):
    """Full human-readable mega-audit report."""
    L = []
    L.append(f"# Mega audit — {audit['target']}")
    L.append("")
    L.append(f"As of {audit['as_of']}. Horizon: +{audit['horizon_years']} years. "
             f"Generated by repo-time-machine {audit['version']} (seed {audit['seed']}).")
    L.append("")
    p = audit["parameters"]
    L.append("## Simulation parameters")
    L.append("")
    L.append(f"- Users today: {p['users_initial']:,} growing {p['growth_per_year'] * 100:.0f}%/year")
    L.append(f"- Traffic today: {p['rps_initial']} rps, growing with users")
    L.append(f"- Data today: {p['data_gb_initial']} GB, growing {p['data_growth_per_year'] * 100:.0f}%/year")
    L.append(f"- Stack capacity: {p['rps_capacity']} rps · storage ceiling: {p['data_cap_gb']} GB · "
             f"CI: {p['ci_capacity_builds_per_day']} builds/day (from {p['builds_per_day_initial']}/day)")
    L.append(f"- Engineer cost: ${p['hourly_rate_usd']}/hour")
    L.append("")

    fb = audit["first_break"]
    L.append("## First break point — the system breaks here first")
    L.append("")
    vulns = audit.get("vulnerabilities") or {}
    if vulns.get("total"):
        L.append(f"Open CVEs (OSV.dev): **{vulns['total']}** "
                 f"({vulns.get('critical', 0)} critical, {vulns.get('high', 0)} high, "
                 f"{vulns.get('medium', 0)} medium) — they weigh on the failure "
                 "probability below; see Assumptions for the weights.")
        L.append("")
    if fb:
        L.append(f"**{fb['item']}** breaks first — on the **{fb['dimension']}** dimension — "
                 f"on **{fb['date']}** ({fb['days_from_now']} days from now, "
                 f"~{fb['months_from_now']} months), at **{fb['users']:,} users / {fb['rps']} rps**.")
        L.append("")
        L.append(f"How it breaks: {fb['how_it_breaks']}")
    else:
        L.append("_No dated items found — nothing to break on a schedule. "
                 "That does not mean the system is safe; it means no EOL date is known._")
    L.append("")

    L.append("## Break thresholds — when and at how many users each item breaks")
    L.append("")
    L.append("Time break = the real EOL / retirement date. Load break = the user "
             "count at which the component's capacity ceiling is hit (see "
             "Assumptions for the formula). First break = whichever comes first. "
             "CVEs = open vulnerabilities from OSV.dev on that item (0 when the "
             "item has no checked dependency).")
    L.append("")
    L.append("| Item | Time break | Load break | First break | Open CVEs |")
    L.append("| --- | --- | --- | --- | --- |")
    for row in audit["break_table"]:
        load = (row["load_break"] if row["load_break_users"] is not None
                else "—")
        first = (f"{row['first_break']} — {row['first_break_date']} "
                 f"({row['first_break_days_from_now']} days, "
                 f"{row['first_break_users']:,} users / {row['first_break_rps']} rps)")
        cves = row.get("cves") or {}
        cve_txt = (f"{cves.get('total', 0)}"
                   + (f" (worst {cves['worst_severity']})" if cves.get("worst_severity") else ""))
        L.append(f"| {row['item']} | {row['time_break']} (EOL {row['eol']}) | "
                 f"{load} | {first} | {cve_txt} |")
    L.append("")
    if audit["cannot_project"]:
        L.append("### Cannot project — no EOL date known")
        L.append("")
        for item in audit["cannot_project"]:
            L.append(f"- **{item['item']}** ({item['source']}) — {item['reason']}")
        L.append("")

    L.append("## Timeline — the repo, year by year, in production")
    L.append("")
    L.append("| Year | Date | Users | RPS | Data | Expired | Unpatched days | Failure prob. / req |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for t in audit["timeline"]:
        flags = []
        if t["rps_saturated"]:
            flags.append("RPS SATURATED")
        if t["data_cap_reached"]:
            flags.append("DATA CAP")
        if t["ci_saturated"]:
            flags.append("CI SATURATED")
        flag_txt = (" — " + ", ".join(flags)) if flags else ""
        L.append(f"| +{t['year']} | {t['date']} | {t['users']:,} | {t['rps']} | "
                 f"{t['data_gb']} GB | {t['expired_total']} "
                 f"(+{len(t['newly_expired'])} new) | {t['unpatched_days_total']} | "
                 f"{t['failure_probability_per_request']}{flag_txt} |")
    L.append("")
    for t in audit["timeline"]:
        if t["newly_expired"]:
            L.append(f"- **+{t['year']} ({t['date']}):** newly expired: "
                     + ", ".join(t["newly_expired"]) + ".")
    L.append("")

    L.append("## Saturation points — when the system outgrows itself")
    L.append("")
    for key, label in (("rps_capacity", "Traffic capacity"),
                       ("data_cap", "Storage ceiling"),
                       ("ci_capacity", "CI capacity")):
        s = audit["saturation"][key]
        limit = s.get("limit_rps") or s.get("limit_gb") or s.get("limit_builds_per_day")
        unit = "rps" if key == "rps_capacity" else ("GB" if key == "data_cap" else "builds/day")
        if s["years_from_now"] is None:
            L.append(f"- **{label}** ({limit} {unit}): never reached at current growth.")
        else:
            L.append(f"- **{label}** ({limit} {unit}): reached in {s['years_from_now']} years, "
                     f"on {s['date']}, at {s['users_at_saturation']:,} users.")
    L.append("")

    L.append("## Security windows — days without patches")
    L.append("")
    if not audit["security_windows"]:
        L.append("_No expired items yet — no unpatched windows in this horizon._")
        L.append("")
    for w in audit["security_windows"]:
        worst = w["windows"][-1]
        L.append(f"- **{w['item']}** (EOL {w['eol']}): unpatched {worst['unpatched_days']} days "
                 f"by +{worst['year']} years — severity **{worst['severity'].upper()}**. {w['note']}")
    L.append("")

    L.append("## User simulation — what each persona feels")
    L.append("")
    for persona in audit["personas"]:
        L.append(f"### {persona['name']} ({persona['share_of_traffic'] * 100:.0f}% of traffic)")
        L.append("")
        L.append(f"Pattern: {persona['pattern']}")
        L.append("")
        L.append(f"Breaks first: {persona['breaks_first']}")
        L.append("")
        L.append("| Year | Users | Requests/day | Failure prob. | Failed/day | Impact |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        for y in persona["years"]:
            L.append(f"| +{y['year']} | {y['users']:,} | {y['requests_per_day']:,} | "
                     f"{y['failure_probability']} | {y['failed_requests_per_day']:,} | {y['impact']} |")
        L.append("")

    L.append("## Cost — migrate on time vs late")
    L.append("")
    on_time = audit["costs"]["on_time"]
    L.append(f"- **On time: {on_time['hours']} engineer-hours (${on_time['usd']:,}).**")
    for late in audit["costs"]["late_by_year"]:
        vs = (f"{late['vs_on_time']}x on-time cost"
              if late['vs_on_time'] is not None else "no dated items to migrate")
        L.append(f"- **Migrate at +{late['year']} years ({late['date']}): "
                 f"{late['total_hours']}h (${late['usd']:,}) — {vs}** "
                 f"({late['migration_hours']}h migration + "
                 f"{late['incident_hours']}h from ~{late['expected_incidents']} expected incidents).")
    L.append("")

    L.append("## Migration plan — fix in this order")
    L.append("")
    if not audit["migration_plan"]:
        L.append("_No dated items — no plan to make._")
        L.append("")
    for step in audit["migration_plan"]:
        L.append(f"{step['step']}. **{step['item']}** — deadline {step['deadline']}; "
                 f"first break {step['first_break_date']} ({step['first_break_dimension']}, "
                 f"{step['first_break_users']:,} users). {step['action']}")
    L.append("")

    L.append("## Assumptions — what is real data and what is projection")
    L.append("")
    for assumption in audit["assumptions"]:
        L.append(f"- {assumption}")
    L.append("")
    return "\n".join(L)


def render_mega_console(audit):
    """Short console summary: the answer first, then the table."""
    lines = []
    fb = audit["first_break"]
    lines.append("MEGA AUDIT — first break point:")
    vulns = audit.get("vulnerabilities") or {}
    if vulns.get("total"):
        lines.append(f"  Open CVEs (OSV.dev): {vulns['total']} "
                     f"({vulns.get('critical', 0)} critical, {vulns.get('high', 0)} high, "
                     f"{vulns.get('medium', 0)} medium) — factored into failure probability.")
    if fb:
        lines.append(f"  {fb['item']} breaks FIRST — {fb['dimension']} — on {fb['date']} "
                     f"({fb['days_from_now']} days, ~{fb['months_from_now']} months), "
                     f"at {fb['users']:,} users / {fb['rps']} rps")
    else:
        lines.append("  No dated items — no scheduled break point.")
    lines.append("")
    lines.append("Break thresholds (time | users):")
    for row in audit["break_table"]:
        load = (f"{row['load_break_users']:,} users / {row['load_break_rps']} rps"
                if row["load_break_users"] is not None else "no load threshold")
        lines.append(f"  {row['item']}: {row['time_break']} (EOL {row['eol']}) | "
                     f"load: {load} | first: {row['first_break']} {row['first_break_date']}")
    if audit["cannot_project"]:
        lines.append("")
        lines.append(f"{len(audit['cannot_project'])} item(s) cannot be projected "
                     "(no EOL date known — see the report).")
    lines.append("")
    lines.append("Timeline:")
    for t in audit["timeline"]:
        flags = []
        if t["rps_saturated"]:
            flags.append("RPS SATURATED")
        if t["data_cap_reached"]:
            flags.append("DATA CAP")
        if t["ci_saturated"]:
            flags.append("CI SATURATED")
        flag_txt = (" [" + ", ".join(flags) + "]") if flags else ""
        lines.append(f"  +{t['year']}y {t['date']}: {t['users']:,} users, {t['rps']} rps, "
                     f"{t['data_gb']} GB, {t['expired_total']} expired, "
                     f"fail/req {t['failure_probability_per_request']}{flag_txt}")
    on_time = audit["costs"]["on_time"]
    last = audit["costs"]["late_by_year"][-1] if audit["costs"]["late_by_year"] else None
    lines.append("")
    lines.append(f"Cost on time: {on_time['hours']}h (${on_time['usd']:,})"
                 + (f" — waiting +{last['year']}y costs {last['total_hours']}h "
                    f"(${last['usd']:,}, {last['vs_on_time']}x)" if last and last['vs_on_time'] is not None else
                    (f" — waiting +{last['year']}y costs {last['total_hours']}h "
                     f"(${last['usd']:,})" if last else "")))
    return "\n".join(lines)
