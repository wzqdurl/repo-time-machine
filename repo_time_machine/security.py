"""security: what an expired item actually risks, in plain language.

Rules, by design:
  * Only facts that can be cited in SOURCES.md are stated. Anything
    else is "unknown", never a scare story.
  * Expired runtime: after EOL the vendor stops shipping security
    fixes — that is what end-of-life means (endoflife.date and the
    vendor lifecycle pages; see SOURCES.md).
  * Expired action major: the action runs on a Node runtime GitHub
    removed from runners (Node 16 removed 2024-11-12, Node 20
    removed 2026-09-23 — GitHub changelog, SOURCES.md).
  * pull_request_target / workflow_run + old checkout: checkout v7
    blocks fork-PR checkouts under those triggers, and GitHub's
    2026-06-18 changelog made safer pull_request_target defaults;
    the same refusal was backported to v4/v5/v6 in July 2026
    (SOURCES.md). A workflow using one of those triggers with an
    old checkout is flagged; a workflow using the trigger with v7
    gets a review note, not an alarm.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from .eol import lookup_action


def _workflow_triggers(root):
    """Map workflow file -> set of triggers found in it.

    Only the `on:` block is read, as plain text — no YAML parsing
    of untrusted content beyond line matching.
    """
    root = Path(root)
    triggers = {}
    wf_dir = root / ".github" / "workflows"
    if not wf_dir.is_dir():
        return triggers
    for path in sorted(wf_dir.glob("*.y*ml")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        found = set()
        for trigger in ("pull_request_target", "workflow_run", "pull_request"):
            if re.search(rf"(?m)^\s*[- ]?\s*{trigger}\b", text):
                found.add(trigger)
            elif trigger in text and re.search(rf"\b{trigger}\b", text):
                found.add(trigger)
        if found:
            triggers[f".github/workflows/{path.name}"] = found
    return triggers


def security_flags(root, findings, as_of):
    """Return a list of flag dicts: severity, title, detail, source, citation."""
    root = Path(root)
    flags = []

    def add(severity, title, detail, source, citation):
        # Same risk pinned in several files is ONE flag, with all
        # its sources listed — not one flag per file.
        key = (severity, title)
        for flag in flags:
            if (flag["severity"], flag["title"]) == key:
                if source not in flag["source"]:
                    flag["source"] += f", {source}"
                return
        flags.append({
            "severity": severity, "title": title, "detail": detail,
            "source": source, "citation": citation,
        })

    for finding in findings:
        if not finding.eol_known or finding.eol is None:
            continue
        days = (finding.eol - as_of).days
        if days >= 0:
            continue  # only expired items get security flags
        if finding.kind == "runtime":
            add("high",
                f"{finding.name} {finding.current} is past end of life",
                f"Support ended {finding.eol.isoformat()} ({-days} days ago). "
                "After end of life the vendor stops shipping security fixes "
                "for this version — known vulnerabilities in it are not patched. "
                "Upgrade before the next dependency that refuses to install on it.",
                finding.source,
                "endoflife.date and the vendor lifecycle pages (SOURCES.md).")
        elif finding.kind == "base-image":
            add("high",
                f"Base image {finding.name} is past end of life",
                f"Support ended {finding.eol.isoformat()} ({-days} days ago). "
                "Images built on it stop receiving security fixes for the "
                "underlying runtime/OS. Rebuild on a supported base image.",
                finding.source,
                "endoflife.date and the vendor lifecycle pages (SOURCES.md).")
        elif finding.kind == "action":
            add("high",
                f"{finding.name} {finding.current} runs on a removed Node runtime",
                f"This major was retired {finding.eol.isoformat()} ({-days} days ago) "
                "when GitHub removed its Node runtime from runners "
                "(Node 16 removed 2024-11-12, Node 20 removed 2026-09-23). "
                "Workflows using it can fail or run on an unpatched runtime.",
                finding.source,
                "GitHub changelog 2023-09-22 and 2024-03-07 (SOURCES.md).")
        elif finding.kind == "runner":
            add("high",
                f"Runner {finding.current} is retired",
                f"Retired {finding.eol.isoformat()} ({-days} days ago). "
                "Jobs on a retired runner image do not run; move the job to a "
                "supported image (ubuntu-24.04).",
                finding.source,
                "GitHub runner retirement notices (SOURCES.md).")
        elif finding.kind == "api":
            add("critical",
                f"{finding.name} {finding.current} is retired",
                f"Shut down {finding.eol.isoformat()} ({-days} days ago). "
                "A retired model or API version does not degrade — "
                "requests to it fail outright. Migrate to the replacement "
                "named in the report before the next deploy.",
                finding.source,
                "Vendor deprecations pages (SOURCES.md).")
        elif finding.kind == "framework":
            add("high",
                f"{finding.name} {finding.current} is past end of life",
                f"Support ended {finding.eol.isoformat()} ({-days} days ago). "
                "After end of life the vendor stops shipping security fixes "
                "for this framework version — known vulnerabilities in it "
                "are not patched.",
                finding.source,
                "endoflife.date and the vendor lifecycle pages (SOURCES.md).")
        elif finding.kind == "service":
            add("high",
                f"{finding.name} is past end of life",
                f"Support ended {finding.eol.isoformat()} ({-days} days ago). "
                "The service runs on an unsupported image version — it "
                "stops receiving security fixes. Bump the image tag in "
                "the compose file.",
                finding.source,
                "endoflife.date and the vendor lifecycle pages (SOURCES.md).")

    # Unpinned compose images: image:latest moves under you.
    for finding in findings:
        if finding.kind != "service":
            continue
        if "unpinned" not in finding.note.lower():
            continue
        add("medium",
            f"{finding.name} uses an unpinned image",
            "The service runs whatever :latest resolves to today. A "
            "rebuild can silently change the version — including to one "
            "with a different lifecycle — and there is no EOL date to "
            "plan against. Pin the image to a version.",
            finding.source,
            "Compose file (SOURCES.md).")

    # Real vulnerabilities from OSV.dev (v6): a dependency with an
    # exact version and open CVEs is a known hole today, not a future
    # date. One flag per package, worst severity first.
    for finding in findings:
        if finding.kind != "dependency" or not finding.vulns:
            continue
        worst = min((v["severity"] for v in finding.vulns),
                    key=lambda s: {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}.get(s, 4))
        critical = sum(1 for v in finding.vulns if v["severity"] == "critical")
        top = sorted(finding.vulns,
                     key=lambda v: {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}.get(v["severity"], 4))[:3]
        fixes = sorted({v["fixed_version"] for v in finding.vulns if v.get("fixed_version")})
        detail = (f"{finding.name} {finding.exact_version or finding.current} has "
                  f"{len(finding.vulns)} open vulnerabilit{'y' if len(finding.vulns) == 1 else 'ies'} "
                  f"({critical} critical) according to OSV.dev: " +
                  ", ".join(f"{v['id']} [{v['severity']}]" + (f" (fixed in {v['fixed_version']})" if v.get("fixed_version") else " (no fix published)") for v in top) +
                  (f", and {len(finding.vulns) - 3} more." if len(finding.vulns) > 3 else "."))
        if fixes:
            detail += f" Upgrade to {fixes[0]}" + (f" (or newer: {', '.join(fixes)})" if len(fixes) > 1 else "") + " to close them."
        else:
            detail += " No fix is published yet — check the package's advisories."
        add("critical" if worst == "critical" else "high",
            f"{finding.name} {finding.exact_version or finding.current} has {len(finding.vulns)} open CVE(s)",
            detail, finding.source, "OSV.dev (api.osv.dev), checked 2026-12-07 (SOURCES.md).")

    # pull_request_target / workflow_run + checkout version.
    triggers = _workflow_triggers(root)
    for rel, found in sorted(triggers.items()):
        dangerous = found & {"pull_request_target", "workflow_run"}
        if not dangerous:
            continue
        checkout = [f for f in findings
                    if f.kind == "action" and f.name == "actions/checkout"
                    and f.source == rel]
        if not checkout:
            add("medium",
                f"{rel} uses {', '.join(sorted(dangerous))} with no checkout pin found",
                "This trigger runs in the context of the base repo, so what it "
                "checks out and what secrets it can reach deserve a review. "
                "No actions/checkout pin was found in this workflow to judge.",
                rel,
                "GitHub blog, 2026-06-18, safer pull_request_target defaults (SOURCES.md).")
            continue
        current = checkout[0].current
        major = re.match(r"v(\d+)", current)
        major_n = int(major.group(1)) if major else None
        if major_n is not None and major_n < 7:
            add("critical",
                f"{rel} uses {', '.join(sorted(dangerous))} with actions/checkout {current}",
                "checkout v7 blocks fork-PR checkouts under pull_request_target "
                "and workflow_run, and the same refusal was backported to v4/v5/v6 "
                "in July 2026 — workflows like this fail with 'Refusing to check "
                "out fork pull request code'. Upgrade checkout to v7 and review "
                "what the workflow checks out before merging.",
                rel,
                "GitHub blog, 2026-06-18, safer pull_request_target defaults (SOURCES.md).")
        else:
            add("medium",
                f"{rel} uses {', '.join(sorted(dangerous))} with actions/checkout {current}",
                "checkout v7 already blocks fork-PR checkouts under this trigger. "
                "Still worth a review: this trigger runs in the base-repo context, "
                "so check what the workflow does with secrets and checkouts.",
                rel,
                "GitHub blog, 2026-06-18, safer pull_request_target defaults (SOURCES.md).")
    return flags


def render_security(flags):
    """Markdown section for a security-flags result."""
    lines = ["## Security — what the expired items actually risk", ""]
    if not flags:
        lines.append("_No security flags: nothing in this repo is expired, and no "
                     "workflow uses pull_request_target or workflow_run._")
        lines.append("")
        return "\n".join(lines)
    order = {"critical": 0, "high": 1, "medium": 2}
    for flag in sorted(flags, key=lambda f: order.get(f["severity"], 3)):
        lines.append(f"### [{flag['severity'].upper()}] {flag['title']}")
        lines.append("")
        lines.append(flag["detail"])
        lines.append("")
        lines.append(f"Source: `{flag['source']}` — {flag['citation']}")
        lines.append("")
    return "\n".join(lines)
