"""Risk classification, timeline and report rendering (Markdown + HTML).

Risk rule (documented in the README, so reviewers can check it):
  expired       EOL date is before as_of
  red           EOL within 180 days of as_of
  yellow        EOL within 365 days of as_of
  green         EOL more than 365 days away
  unknown       no EOL date known - never guessed
"""
from __future__ import annotations

import html
from datetime import date, timedelta
from pathlib import Path

RISK_ORDER = {"expired": 0, "red": 1, "yellow": 2, "green": 3, "unknown": 4}
RISK_LABEL = {
    "expired": "EXPIRED",
    "red": "HIGH",
    "yellow": "SOON",
    "green": "OK",
    "unknown": "UNKNOWN",
}


def risk_for(finding, as_of):
    if not finding.eol_known or finding.eol is None:
        return "unknown"
    days = (finding.eol - as_of).days
    if days < 0:
        return "expired"
    if days < 180:
        return "red"
    if days < 365:
        return "yellow"
    return "green"


def days_left(finding, as_of):
    if not finding.eol_known or finding.eol is None:
        return None
    return (finding.eol - as_of).days


def sort_for_migration(findings, as_of):
    """Migration order: what breaks first, first. Unknown EOL last."""
    def key(finding):
        if not finding.eol_known or finding.eol is None:
            return (1, date.max, RISK_ORDER["unknown"])
        return (0, finding.eol, RISK_ORDER[risk_for(finding, as_of)])
    return sorted(findings, key=key)


def display_name(finding):
    """'Node.js 20', but 'node:18-alpine' not 'node:18-alpine 18'."""
    if finding.current and str(finding.current) in str(finding.name):
        return str(finding.name)
    return f"{finding.name} {finding.current}"


def migration_groups(findings, as_of):
    """Collapse dated findings that are the same thing pinned in
    several places (e.g. Node 18 in package.json, .nvmrc and the
    Dockerfile) into one migration step, listing every source.
    Returns a list of dicts, earliest EOL first."""
    ordered = [f for f in sort_for_migration(findings, as_of)
               if f.eol_known and f.eol is not None]
    groups = {}
    order = []
    for finding in ordered:
        # Group by EOL date + version number, not by display name:
        # Node 18 in package.json, .nvmrc and "FROM node:18-alpine"
        # is one migration, not three.
        key = (finding.eol, str(finding.current))
        if key not in groups:
            groups[key] = {"finding": finding, "sources": []}
            order.append(key)
        group = groups[key]
        # Prefer the plain runtime finding as the representative.
        if finding.kind == "runtime":
            group["finding"] = finding
        if finding.source not in group["sources"]:
            group["sources"].append(finding.source)
    return [groups[key] for key in order]


def timeline_buckets(findings, as_of):
    """Group dated findings into: already expired, next 6 months,
    6-12 months, 1-2 years, beyond 2 years. Returns an ordered list
    of (label, [findings])."""
    buckets = [
        ("Already expired", []),
        ("Next 6 months", []),
        ("6-12 months", []),
        ("1-2 years", []),
        ("Beyond 2 years", []),
    ]
    for finding in findings:
        if not finding.eol_known or finding.eol is None:
            continue
        days = (finding.eol - as_of).days
        if days < 0:
            buckets[0][1].append(finding)
        elif days < 180:
            buckets[1][1].append(finding)
        elif days < 365:
            buckets[2][1].append(finding)
        elif days < 730:
            buckets[3][1].append(finding)
        else:
            buckets[4][1].append(finding)
    for _, items in buckets:
        items.sort(key=lambda f: f.eol)
    return buckets


def summary_counts(findings, as_of):
    counts = {key: 0 for key in RISK_LABEL}
    for finding in findings:
        counts[risk_for(finding, as_of)] += 1
    counts["total"] = len(findings)
    counts["dated"] = sum(1 for f in findings if f.eol_known and f.eol is not None)
    return counts


def _fmt_days(days):
    if days is None:
        return "unknown"
    if days < 0:
        return f"{-days} days ago"
    if days == 0:
        return "today"
    return f"{days} days"


def _fmt_eol(finding):
    if not finding.eol_known:
        return "unknown - verify"
    if finding.eol is None:
        return "no fixed date"
    return finding.eol.isoformat()


def osv_summary(findings):
    """Totals across OSV results attached to findings."""
    totals = {"packages_checked": 0, "packages_vulnerable": 0,
              "packages_unavailable": 0, "packages_capped": 0, "packages_not_pinned": 0,
              "vulns_total": 0, "critical": 0, "high": 0, "medium": 0,
              "low": 0, "unknown": 0}
    for finding in findings:
        if finding.kind != "dependency":
            continue
        if finding.vuln_status == "ok":
            totals["packages_checked"] += 1
            if finding.vulns:
                totals["packages_vulnerable"] += 1
            for vuln in finding.vulns:
                totals["vulns_total"] += 1
                totals[vuln["severity"]] = totals.get(vuln["severity"], 0) + 1
        elif finding.vuln_status == "unavailable":
            totals["packages_unavailable"] += 1
        elif finding.vuln_status == "capped":
            totals["packages_capped"] += 1
        elif finding.vuln_status == "not-pinned":
            totals["packages_not_pinned"] += 1
    return totals


def render_json(target_label, findings, skipped, as_of, counts):
    """Machine-readable report for CI: one JSON object.

    Every finding carries its EOL date (ISO, or null), days left
    (negative = expired, null = unknown) and risk level, so a CI job
    can fail on expired items without parsing console output, e.g.:

        repo-time-machine ./my-project --json report.json
        python3 -c "import json,sys; d=json.load(open('report.json')); sys.exit(1 if d['summary']['expired'] else 0)"
    """
    def finding_json(finding):
        days = days_left(finding, as_of)
        return {
            "kind": finding.kind,
            "name": display_name(finding),
            "current": finding.current,
            "source": finding.source,
            "eol": finding.eol.isoformat() if finding.eol is not None else None,
            "eol_known": bool(finding.eol_known),
            "days_left": days,
            "risk": risk_for(finding, as_of),
            "action": finding.action,
            "note": finding.note,
            "extra": finding.extra,
            "ecosystem": finding.ecosystem,
            "exact_version": finding.exact_version,
            "vuln_status": finding.vuln_status,
            "vulnerabilities": [
                {
                    "id": vuln["id"],
                    "osv_id": vuln["osv_id"],
                    "severity": vuln["severity"],
                    "cvss_score": vuln["cvss_score"],
                    "summary": vuln["summary"],
                    "fixed_version": vuln["fixed_version"],
                }
                for vuln in finding.vulns
            ],
        }

    return {
        "tool": "repo-time-machine",
        "version": "0.7.0",
        "target": target_label,
        "as_of": as_of.isoformat(),
        "osv": osv_summary(findings),
        "summary": {
            "total": counts["total"],
            "expired": counts["expired"],
            "high": counts["red"],
            "soon": counts["yellow"],
            "ok": counts["green"],
            "unknown": counts["unknown"],
            "dated": counts["dated"],
        },
        "migration_order": [
            display_name(group["finding"])
            for group in migration_groups(findings, as_of)
        ],
        "findings": [finding_json(f) for f in sort_for_migration(findings, as_of)],
        "skipped": list(skipped),
    }


def render_markdown(target_label, findings, skipped, as_of, counts):
    lines = []
    lines.append(f"# Repo Time Machine - {target_label}")
    lines.append("")
    lines.append(f"As of {as_of.isoformat()}. Generated by repo-time-machine 0.7.0.")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total items checked: {counts['total']}")
    lines.append(f"- Expired: {counts['expired']} | High (<180 days): {counts['red']} | "
                 f"Soon (<365 days): {counts['yellow']} | OK: {counts['green']} | "
                 f"Unknown EOL: {counts['unknown']}")
    lines.append("")
    osv = osv_summary(findings)
    if osv["packages_checked"] or osv["packages_unavailable"] or osv["packages_not_pinned"]:
        lines.append("## Vulnerabilities (OSV.dev)")
        lines.append("")
        lines.append(f"- Packages checked against OSV.dev: {osv['packages_checked']} "
                     f"({osv['packages_vulnerable']} vulnerable, "
                     f"{osv['packages_unavailable']} check unavailable, "
                     f"{osv['packages_not_pinned']} not pinned — version unknown, cannot check)")
        lines.append(f"- Open vulnerabilities: {osv['vulns_total']} "
                     f"({osv['critical']} critical, {osv['high']} high, "
                     f"{osv['medium']} medium, {osv['low']} low, {osv['unknown']} unrated)")
        lines.append("")
        vulnerable = [f for f in findings if f.kind == "dependency" and f.vulns]
        if vulnerable:
            lines.append("| Package | Version | Vulnerability | Severity | Fixed in |")
            lines.append("| --- | --- | --- | --- | --- |")
            for finding in sorted(vulnerable, key=lambda f: f.name):
                for vuln in finding.vulns:
                    fixed = vuln["fixed_version"] or "no fix published"
                    lines.append(f"| {finding.name} | {finding.exact_version or finding.current} | "
                                 f"{vuln['id']} | {vuln['severity']} | {fixed} |")
            lines.append("")
        else:
            lines.append("_No open vulnerabilities found in the checked packages._")
            lines.append("")
    lines.append("## Timeline 2026-2028")
    lines.append("")
    lines.append("What breaks, and when. Unknown items are listed separately - their dates were not guessed.")
    lines.append("")
    for label, items in timeline_buckets(findings, as_of):
        lines.append(f"### {label}")
        lines.append("")
        if not items:
            lines.append("- _Nothing in this window._")
        for finding in items:
            days = days_left(finding, as_of)
            lines.append(f"- **{display_name(finding)}** - EOL {_fmt_eol(finding)} "
                         f"({_fmt_days(days)}) - {finding.source} - {finding.action}")
        lines.append("")
    unknown = [f for f in findings if not f.eol_known or f.eol is None]
    if unknown:
        lines.append("### Unknown EOL - verify upstream")
        lines.append("")
        for finding in unknown:
            lines.append(f"- **{display_name(finding)}** - {finding.source} - {finding.note}")
        lines.append("")
    lines.append("## Migration order - fix what breaks first")
    lines.append("")
    groups = migration_groups(findings, as_of)
    if not groups:
        lines.append("_No dated items found._")
    for i, group in enumerate(groups, 1):
        finding = group["finding"]
        days = days_left(finding, as_of)
        sources = ", ".join(group["sources"])
        lines.append(f"{i}. **{display_name(finding)}** - EOL {_fmt_eol(finding)} "
                     f"({_fmt_days(days)}) - pinned in: {sources} - {finding.action}")
    lines.append("")
    lines.append("## All findings")
    lines.append("")
    lines.append("| What | Current | Source | EOL | Days left | Risk | What to do |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for finding in sort_for_migration(findings, as_of):
        days = days_left(finding, as_of)
        lines.append(f"| {display_name(finding)} | {finding.current} | {finding.source} | {_fmt_eol(finding)} | "
                     f"{_fmt_days(days)} | {RISK_LABEL[risk_for(finding, as_of)]} | {finding.action} |")
    lines.append("")
    if skipped:
        lines.append("## Not checked")
        lines.append("")
        for item in skipped:
            lines.append(f"- {item}")
        lines.append("")
    lines.append("## Method")
    lines.append("")
    lines.append("Risk: expired = EOL before today; high = EOL within 180 days; soon = within 365 days; "
                 "otherwise OK. Unknown means no EOL date was found in the embedded table or live fetch - "
                 "the date was not guessed. EOL dates: endoflife.date and vendor lifecycle pages, "
                 "verified 2026-12-05/07; see SOURCES.md. Vulnerabilities: OSV.dev (api.osv.dev), "
                 "checked only for dependencies with an exact pinned or locked version; ranges are "
                 "never treated as versions. Dependabot and Renovate react to new versions as "
                 "they ship; this tool looks forward to the date the thing you already run stops being supported.")
    lines.append("")
    return "\n".join(lines)


_CSS = """
:root{--bg:#0d1117;--panel:#161b22;--text:#e6edf3;--muted:#8b949e;--line:#30363d;
--red:#ff7b72;--yellow:#d29922;--green:#3fb950;--grey:#8b949e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
.wrap{max-width:900px;margin:0 auto;padding:40px 20px 80px}
h1{font-size:32px;line-height:1.2;margin:0 0 8px}h2{font-size:22px;margin:40px 0 12px;
border-bottom:1px solid var(--line);padding-bottom:8px}h3{font-size:17px;margin:24px 0 8px}
p.muted,.muted{color:var(--muted)}a{color:#58a6ff}
.cards{display:flex;flex-wrap:wrap;gap:12px;margin:24px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px 20px;min-width:130px}
.card b{font-size:28px;display:block}.card span{color:var(--muted);font-size:13px}
.card.red b{color:var(--red)}.card.yellow b{color:var(--yellow)}.card.green b{color:var(--green)}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:600}
.pill.expired,.pill.red{background:#ff7b7222;color:var(--red);border:1px solid var(--red)}
.pill.yellow{background:#d2992222;color:var(--yellow);border:1px solid var(--yellow)}
.pill.green{background:#3fb95022;color:var(--green);border:1px solid var(--green)}
.pill.unknown{background:#8b949e22;color:var(--grey);border:1px solid var(--grey)}
ol.mig li{margin:10px 0}code{background:#ffffff14;padding:2px 6px;border-radius:5px;font-size:13px}
footer{margin-top:48px;color:var(--muted);font-size:13px;border-top:1px solid var(--line);padding-top:16px}
.timeline{border-left:2px solid var(--line);margin-left:6px;padding-left:20px}
.timeline h3{margin-top:20px}.timeline ul{margin:6px 0;padding-left:18px}
"""


def render_html(target_label, findings, skipped, as_of, counts):
    esc = html.escape
    parts = []
    parts.append("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n")
    parts.append("<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n")
    parts.append(f"<title>Repo Time Machine - {esc(target_label)}</title>\n")
    parts.append(f"<style>{_CSS}</style>\n</head>\n<body>\n<div class=\"wrap\">\n")
    parts.append(f"<h1>Repo Time Machine</h1>\n<p class=\"muted\">{esc(target_label)} &middot; as of {as_of.isoformat()} &middot; generated by repo-time-machine 0.7.0</p>\n")
    parts.append("<div class=\"cards\">")
    for key, label in (("expired", "Expired"), ("red", "High &lt;180d"), ("yellow", "Soon &lt;365d"), ("green", "OK"), ("unknown", "Unknown")):
        css = "red" if key in ("expired", "red") else ("yellow" if key == "yellow" else ("green" if key == "green" else ""))
        parts.append(f"<div class=\"card {css}\"><b>{counts[key]}</b><span>{label}</span></div>")
    parts.append("</div>\n")
    osv = osv_summary(findings)
    if osv["packages_checked"] or osv["packages_unavailable"] or osv["packages_not_pinned"]:
        parts.append("<h2>Vulnerabilities (OSV.dev)</h2>\n")
        parts.append(f"<p>{osv['packages_checked']} packages checked against OSV.dev "
                     f"({osv['packages_vulnerable']} vulnerable, "
                     f"{osv['packages_unavailable']} check unavailable, "
                     f"{osv['packages_not_pinned']} not pinned). "
                     f"<b>{osv['vulns_total']} open vulnerabilities</b> "
                     f"({osv['critical']} critical, {osv['high']} high, "
                     f"{osv['medium']} medium, {osv['low']} low).</p>\n")
        vulnerable = [f for f in findings if f.kind == "dependency" and f.vulns]
        if vulnerable:
            parts.append("<table>\n<tr><th>Package</th><th>Version</th><th>Vulnerability</th><th>Severity</th><th>Fixed in</th></tr>\n")
            for finding in sorted(vulnerable, key=lambda f: f.name):
                for vuln in finding.vulns:
                    fixed = vuln["fixed_version"] or "no fix published"
                    parts.append(f"<tr><td>{esc(finding.name)}</td><td>{esc(finding.exact_version or finding.current)}</td>"
                                 f"<td>{esc(vuln['id'])}</td><td>{esc(vuln['severity'])}</td>"
                                 f"<td>{esc(fixed)}</td></tr>\n")
            parts.append("</table>\n")
        else:
            parts.append("<p class=\"muted\">No open vulnerabilities found in the checked packages.</p>\n")
    parts.append("<h2>Timeline</h2>\n<div class=\"timeline\">\n")
    for label, items in timeline_buckets(findings, as_of):
        parts.append(f"<h3>{esc(label)}</h3>\n")
        if not items:
            parts.append("<p class=\"muted\">Nothing in this window.</p>\n")
        else:
            parts.append("<ul>\n")
            for finding in items:
                days = days_left(finding, as_of)
                parts.append(f"<li><b>{esc(display_name(finding))}</b> &mdash; EOL {esc(_fmt_eol(finding))} "
                             f"({_fmt_days(days)}) &middot; <code>{esc(finding.source)}</code><br>"
                             f"<span class=\"muted\">{esc(finding.action)}</span></li>\n")
            parts.append("</ul>\n")
    unknown = [f for f in findings if not f.eol_known or f.eol is None]
    if unknown:
        parts.append("<h3>Unknown EOL &mdash; verify upstream</h3>\n<ul>\n")
        for finding in unknown:
            parts.append(f"<li><b>{esc(display_name(finding))}</b> &middot; <code>{esc(finding.source)}</code><br>"
                         f"<span class=\"muted\">{esc(finding.note)}</span></li>\n")
        parts.append("</ul>\n")
    parts.append("</div>\n")
    parts.append("<h2>Migration order &mdash; fix what breaks first</h2>\n<ol class=\"mig\">\n")
    groups = migration_groups(findings, as_of)
    if not groups:
        parts.append("<li>No dated items found.</li>\n")
    for group in groups:
        finding = group["finding"]
        days = days_left(finding, as_of)
        sources = ", ".join(group["sources"])
        parts.append(f"<li><b>{esc(display_name(finding))}</b> &mdash; EOL {esc(_fmt_eol(finding))} "
                     f"({_fmt_days(days)}) &middot; pinned in: <code>{esc(sources)}</code><br>"
                     f"<span class=\"muted\">{esc(finding.action)}</span></li>\n")
    parts.append("</ol>\n")
    parts.append("<h2>All findings</h2>\n<table>\n<tr><th>What</th><th>Current</th><th>Source</th><th>EOL</th><th>Days left</th><th>Risk</th><th>What to do</th></tr>\n")
    for finding in sort_for_migration(findings, as_of):
        risk = risk_for(finding, as_of)
        days = days_left(finding, as_of)
        parts.append(f"<tr><td>{esc(display_name(finding))}</td><td>{esc(finding.current)}</td>"
                     f"<td><code>{esc(finding.source)}</code></td><td>{esc(_fmt_eol(finding))}</td>"
                     f"<td>{_fmt_days(days)}</td><td><span class=\"pill {risk}\">{RISK_LABEL[risk]}</span></td>"
                     f"<td>{esc(finding.action)}</td></tr>\n")
    parts.append("</table>\n")
    if skipped:
        parts.append("<h2>Not checked</h2>\n<ul>\n")
        for item in skipped:
            parts.append(f"<li>{esc(item)}</li>\n")
        parts.append("</ul>\n")
    parts.append("<footer>Risk: expired = EOL before today; high = within 180 days; soon = within 365 days; "
                 "otherwise OK. Unknown means no EOL date was found - the date was not guessed. "
                 "EOL dates: endoflife.date and vendor lifecycle pages, verified 2026-12-05 (see SOURCES.md). "
                 "This report is a single self-contained file and works offline.</footer>\n")
    parts.append("</div>\n</body>\n</html>\n")
    return "".join(parts)
