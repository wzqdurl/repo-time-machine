"""CLI: repo-time-machine <path-or-github-url> [--html] [--md] [--as-of] [--offline]

v3: report + --fix, plus --future-test (prove the fix works),
--pr (a ready-to-open PR bundle), --blast-radius and --security.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from .detect import detect
from .report import (display_name, migration_groups, render_html,
                     render_json, render_markdown, risk_for,
                     sort_for_migration, summary_counts)

__version__ = "0.7.0"


def parse_as_of(text):
    try:
        year, month, day = (int(part) for part in text.split("-"))
        return date(year, month, day)
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError(f"not a YYYY-MM-DD date: {text!r}")


def is_github_url(target):
    return bool(re.match(r"^(https?://github\.com/|git@github\.com:)", target)) or (
        re.match(r"^[\w.\-]+/[\w.\-]+$", target) is not None and "/" in target
        and not Path(target).exists()
    )


def normalise_github_url(target):
    if target.startswith("git@github.com:"):
        return "https://github.com/" + target[len("git@github.com:"):]
    if re.match(r"^[\w.\-]+/[\w.\-]+$", target):
        return f"https://github.com/{target}.git"
    if target.endswith(".git"):
        return target
    return target + ".git"


def resolve_target(target):
    """Return (local_path, label, temp_dir_or_None).

    Local paths are used as-is. GitHub URLs / owner/repo are cloned
    shallowly into a temporary directory.
    """
    path = Path(target)
    if path.exists():
        return path.resolve(), str(path), None
    if is_github_url(target):
        url = normalise_github_url(target)
        if shutil.which("git") is None:
            raise SystemExit("git is required to clone a GitHub URL, and git was not found on PATH.")
        tmp = tempfile.mkdtemp(prefix="repo-time-machine-")
        result = subprocess.run(
            ["git", "clone", "--depth", "1", url, tmp + "/repo"],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            shutil.rmtree(tmp, ignore_errors=True)
            raise SystemExit(f"Could not clone {url}: {result.stderr.strip().splitlines()[-1] if result.stderr.strip() else 'git clone failed'}")
        return Path(tmp) / "repo", target, tmp
    raise SystemExit(f"Target not found: {target} (not a local path or a GitHub URL)")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="repo-time-machine",
        description="Point at a repo and see what breaks in the next 1-2 years: "
                    "runtimes, base images and GitHub Actions reaching end of life. "
                    "v3 also proves the fix works (--future-test) and builds a "
                    "ready-to-open PR bundle (--pr).",
    )
    parser.add_argument("target", help="local repo path, GitHub URL, or owner/repo")
    parser.add_argument("--html", metavar="FILE", help="write a single-file HTML report")
    parser.add_argument("--md", metavar="FILE", help="write a Markdown report")
    parser.add_argument("--json", metavar="FILE",
                        help="write a machine-readable JSON report (for CI: "
                             "fail the build when summary.expired > 0)")
    parser.add_argument("--as-of", type=parse_as_of, default=date.today(),
                        help="reference date YYYY-MM-DD (default: today)")
    parser.add_argument("--offline", action="store_true",
                        help="do not try a live endoflife.date fetch; use the embedded table only")
    parser.add_argument("--fix", action="store_true",
                        help="actually apply the upgrades (writes files, then re-scans). "
                             "Local paths only; refuses GitHub URLs.")
    parser.add_argument("--dry-run", action="store_true",
                        help="preview only: print the exact unified diff --fix would apply, "
                             "and write nothing. Safe default for trying out --fix.")
    parser.add_argument("--future-test", action="store_true",
                        help="prove the future works: compile-check all .py/.js files and run "
                             "the repo's own test suite if one exists (never installs anything, "
                             "never runs entrypoints). With --fix, runs before AND after the fix. "
                             "Local paths only.")
    parser.add_argument("--future-test-log", metavar="FILE",
                        help="write the future-test log to this file")
    parser.add_argument("--pr", metavar="DIR",
                        help="write a ready-to-open PR bundle (PR.md + changes.patch) to DIR. "
                             "Nothing is pushed; open the PR yourself. Local paths only.")
    parser.add_argument("--blast-radius", action="store_true",
                        help="show where each expired item bites: exact files and lines that "
                             "reference it, and how many files depend on it.")
    parser.add_argument("--security", action="store_true",
                        help="flag what the expired items actually risk (no security patches "
                             "after EOL; pull_request_target + old checkout), citing SOURCES.md.")
    parser.add_argument("--mega-audit", action="store_true",
                        help="v5 mega audit: project the repo +1/+2/+3/+5 years as if in "
                             "production, simulate users and load, and answer for every risk "
                             "'this breaks in X days' and 'this breaks at Y users / Z rps'. "
                             "Deterministic for a fixed --mega-seed.")
    parser.add_argument("--mega-years", type=int, default=5,
                        help="mega-audit horizon in years (1-10, default 5)")
    parser.add_argument("--mega-users", type=int, default=10000,
                        help="mega-audit: users today (default 10000)")
    parser.add_argument("--mega-growth", type=float, default=0.35,
                        help="mega-audit: user/traffic growth per year, e.g. 0.35 = +35%% (default 0.35)")
    parser.add_argument("--mega-rps", type=float, default=50.0,
                        help="mega-audit: requests/second today (default 50)")
    parser.add_argument("--mega-data-gb", type=float, default=20.0,
                        help="mega-audit: data stored today, GB (default 20)")
    parser.add_argument("--mega-data-growth", type=float, default=0.5,
                        help="mega-audit: data growth per year, e.g. 0.5 = +50%% (default 0.5)")
    parser.add_argument("--mega-seed", type=int, default=42,
                        help="mega-audit: RNG seed for the user simulation (default 42; "
                             "same seed reproduces the same numbers)")
    parser.add_argument("--mega-rps-capacity", type=float, default=1000.0,
                        help="mega-audit: rps one as-is stack sustains before scale-out (default 1000)")
    parser.add_argument("--mega-data-cap-gb", type=float, default=500.0,
                        help="mega-audit: GB before a storage-tier migration is needed (default 500)")
    parser.add_argument("--mega-ci-capacity", type=float, default=200.0,
                        help="mega-audit: CI builds/day the current setup sustains (default 200)")
    parser.add_argument("--mega-builds-per-day", type=float, default=20.0,
                        help="mega-audit: CI builds/day today (default 20)")
    parser.add_argument("--mega-hourly-rate", type=float, default=50.0,
                        help="mega-audit: USD per engineer-hour for cost estimates (default 50)")
    parser.add_argument("--mega-md", metavar="FILE",
                        help="mega-audit: write the full Markdown report to FILE")
    parser.add_argument("--mega-json", metavar="FILE",
                        help="mega-audit: write the full machine-readable JSON report to FILE")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _print_future_summary(title, result):
    compiled = result["compile"]
    print(f"{title}: Python {compiled['py']['passed']}/{compiled['py']['checked']} files compiled OK; "
          f"JavaScript {compiled['js']['passed']}/{compiled['js']['checked']} syntax-checked OK"
          + ("" if compiled["js"]["node_available"] else " (node not installed)"))
    for failure in compiled["py"]["failed"] + compiled["js"]["failed"]:
        print(f"  FAIL {failure['file']}: {failure['error']}")
    if not result["suites"]:
        print(f"{title}: test suite: none found in this repo")
    for suite in result["suites"]:
        if not suite["ran"]:
            print(f"{title}: test suite ({suite['kind']}): NOT RUN - {suite['reason']}")
        else:
            verdict = "PASSED" if suite["passed"] else "FAILED"
            print(f"{title}: test suite ({suite['kind']}): {verdict} (exit {suite['returncode']})")


def main(argv=None):
    args = build_parser().parse_args(argv)
    as_of = args.as_of
    want_fix = bool(args.fix)
    dry_run = bool(args.dry_run)
    want_future = bool(args.future_test)
    want_pr = args.pr is not None
    if (want_fix or dry_run or want_future or want_pr) and not Path(args.target).exists():
        raise SystemExit(
            "--fix, --dry-run, --future-test and --pr only work on a local repo path "
            "(clone the repo first). They never fix a remote clone "
            "created by this tool, and never push anything."
        )

    # Live fetch is best-effort and currently only refreshes the
    # embedded table in memory for the run; the embedded table is
    # always the fallback. (Offline mode skips it entirely.)
    if not args.offline:
        try:
            from .eol import refresh_from_live
            live = refresh_from_live()
            import repo_time_machine.eol as eol_module
            for product, table in live.items():
                embedded = eol_module.TABLES[product]
                for cycle, (eol_date, note, _known) in table.items():
                    if eol_date is not None:
                        embedded[cycle] = (eol_date.isoformat(), note)
        except Exception:
            pass  # offline or fetch failed: embedded table stands

    local_path, label, tmpdir = resolve_target(args.target)
    try:
        findings, skipped = detect(local_path)

        # v6: OSV.dev vulnerability check for exact-version
        # dependencies (pinned or locked). Ranges are never queried.
        osv_totals = None
        if args.offline:
            for finding in findings:
                if finding.kind == "dependency":
                    finding.vuln_status = ("not-pinned" if not finding.exact_version
                                           else "unavailable")
            print("OSV check skipped (--offline) - EOL data only.")
        else:
            from .osv import query_osv, summarize_osv
            packages = []
            for finding in findings:
                if finding.kind != "dependency":
                    continue
                if not finding.exact_version:
                    finding.vuln_status = "not-pinned"
                elif finding.ecosystem:
                    packages.append({"ecosystem": finding.ecosystem,
                                     "name": finding.name,
                                     "version": finding.exact_version})
            try:
                results = query_osv(packages)
                osv_totals = summarize_osv(results)
                for finding in findings:
                    if finding.kind != "dependency" or not finding.exact_version:
                        continue
                    key = (finding.ecosystem, finding.name, finding.exact_version)
                    result = results.get(key)
                    if result is None:
                        finding.vuln_status = "unavailable"
                    else:
                        finding.vuln_status = result["status"]
                        finding.vulns = result.get("vulns", [])
                if osv_totals["packages_unavailable"]:
                    print(f"OSV check: {osv_totals['packages_unavailable']} package(s) could not be "
                          "checked (network or unknown to OSV) - showing EOL data only for them.")
            except Exception as exc:  # noqa: BLE001 - OSV must never break the scan
                print(f"OSV check unavailable ({exc}) - showing EOL data only.")
                for finding in findings:
                    if finding.kind == "dependency" and finding.exact_version:
                        finding.vuln_status = "unavailable"

        counts = summary_counts(findings, as_of)
        ordered = sort_for_migration(findings, as_of)

        # Console summary.
        print(f"repo-time-machine {__version__} - {label} (as of {as_of.isoformat()})")
        print(f"{counts['total']} items: {counts['expired']} expired, {counts['red']} high, "
              f"{counts['yellow']} soon, {counts['green']} ok, {counts['unknown']} unknown EOL")
        print()
        print("Migration order - fix what breaks first:")
        groups = migration_groups(findings, as_of)
        if not groups:
            print("  (no dated items found)")
        for i, group in enumerate(groups, 1):
            finding = group["finding"]
            days = (finding.eol - as_of).days
            when = f"{-days} days ago" if days < 0 else f"in {days} days"
            sources = ", ".join(group["sources"])
            print(f"  {i}. {display_name(finding)} - EOL {finding.eol} ({when}) [{risk_for(finding, as_of)}] - {sources}")
        unknown = [f for f in findings if not f.eol_known or f.eol is None]
        if unknown:
            print()
            print(f"{len(unknown)} items have no known EOL date (not guessed) - see the full report.")
        if osv_totals is not None:
            print()
            not_pinned = sum(1 for f in findings
                             if f.kind == "dependency" and not f.exact_version)
            capped = ""
            if osv_totals.get("packages_capped"):
                capped = (f" ({osv_totals['packages_capped']} exact-version packages "
                          "not checked - cap reached; re-run with a smaller scope or "
                          "a lockfile subset)")
            print(f"Vulnerabilities (OSV.dev): {osv_totals['packages_checked']} packages checked, "
                  f"{osv_totals['packages_vulnerable']} vulnerable, "
                  f"{osv_totals['vulns_total']} open CVEs "
                  f"({osv_totals['critical']} critical, {osv_totals['high']} high, "
                  f"{osv_totals['medium']} medium){capped}")
            if not_pinned:
                print(f"  {not_pinned} dependencies are ranges, not pinned versions - "
                      "install/lock them to check for CVEs.")
            vulnerable = [f for f in findings if f.kind == "dependency" and f.vulns]
            for finding in sorted(vulnerable, key=lambda f: f.name)[:10]:
                worst = sorted(finding.vulns, key=lambda v: {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}.get(v["severity"], 4))
                top = worst[0]
                fixed = f" - fixed in {top['fixed_version']}" if top.get("fixed_version") else " - no fix published"
                print(f"  {finding.name} {finding.exact_version}: {len(finding.vulns)} CVE(s), "
                      f"worst {top['id']} [{top['severity']}]" + fixed)
            if len(vulnerable) > 10:
                print(f"  ... and {len(vulnerable) - 10} more vulnerable packages (see the full report).")
        if skipped:
            print()
            for item in skipped:
                print(f"  not checked: {item}")

        # Blast radius + security, on the current (before-fix) state.
        # Computed before any fix runs, because --fix rewrites the
        # very pins these sections measure. --pr always includes them.
        blast_groups = []
        security_flags = []
        need_blast = bool(args.blast_radius) or want_pr
        need_security = bool(args.security) or want_pr
        if need_blast:
            from .blast import blast_radius, render_blast_radius
            blast_groups = blast_radius(local_path, findings)
        if need_security:
            from .security import render_security, security_flags as _flags
            security_flags = _flags(local_path, findings, as_of)
        if args.blast_radius:
            print()
            print(render_blast_radius(blast_groups))
        if args.security:
            print()
            print(render_security(security_flags))

        # --mega-audit: run on the pre-fix scan (the state the repo is
        # actually in today), whatever --fix does afterwards.
        if args.mega_audit:
            from .mega import MegaParams, render_mega_console, render_mega_markdown, run_mega_audit
            mega_params = MegaParams(
                years=args.mega_years, users=args.mega_users, growth=args.mega_growth,
                rps=args.mega_rps, data_gb=args.mega_data_gb,
                data_growth=args.mega_data_growth, seed=args.mega_seed,
                rps_capacity=args.mega_rps_capacity, data_cap_gb=args.mega_data_cap_gb,
                ci_capacity=args.mega_ci_capacity, builds_per_day=args.mega_builds_per_day,
                hourly_rate=args.mega_hourly_rate,
            )
            try:
                mega_params.validate()
            except ValueError as exc:
                raise SystemExit(f"--mega-audit: {exc}")
            mega = run_mega_audit(findings, as_of, mega_params, label,
                                  vuln_totals=osv_totals)
            print()
            print(render_mega_console(mega))
            if args.mega_md:
                Path(args.mega_md).parent.mkdir(parents=True, exist_ok=True)
                Path(args.mega_md).write_text(render_mega_markdown(mega), encoding="utf-8")
                print(f"\nMega-audit report: {args.mega_md}")
            if args.mega_json:
                import json as _json2
                Path(args.mega_json).parent.mkdir(parents=True, exist_ok=True)
                Path(args.mega_json).write_text(
                    _json2.dumps(mega, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                print(f"Mega-audit JSON: {args.mega_json}")

        # --future-test, before the fix (so before/after can be compared).
        future_before = None
        future_after = None
        if want_future:
            from .future import future_test
            print()
            print("Future-test (before fix):")
            future_before = future_test(local_path)
            _print_future_summary("  Before", future_before)

        # --fix / --dry-run: plan the edits from the scan above.
        edits = []
        diff = ""
        applied = False
        after_findings, after_counts = findings, counts
        if want_fix or dry_run:
            from .fix import apply_edits, plan_fixes, render_diff
            edits = plan_fixes(local_path, findings, as_of)
            if not edits:
                print()
                print("Nothing fixable: no expired or soon-to-expire item has an "
                      "unambiguous upgrade target. Unknown items were left untouched.")
            else:
                diff = render_diff(edits)
                print()
                print(f"Planned fixes ({len(edits)} file(s)): " +
                      "; ".join(f"{edit.rel}: " + ", ".join(edit.descriptions) for edit in edits))
                print(diff, end="" if diff.endswith("\n") else "\n")
            if dry_run:
                print("Dry run - nothing was written. Run without --dry-run to apply it.")
            elif edits:
                changed = apply_edits(local_path, edits)
                applied = True
                print(f"Applied {changed} file(s).")
                after_findings, _after_skipped = detect(local_path)
                # Re-attach the OSV data to the re-scanned findings so
                # the after-fix report keeps it (same package+version).
                osv_by_key = {(f.ecosystem, f.name, f.exact_version): f
                              for f in findings if f.kind == "dependency"}
                for after in after_findings:
                    if after.kind != "dependency":
                        continue
                    before = osv_by_key.get((after.ecosystem, after.name, after.exact_version))
                    if before is not None:
                        after.vulns = before.vulns
                        after.vuln_status = before.vuln_status
                after_counts = summary_counts(after_findings, as_of)
                print()
                print(f"Before: {counts['expired']} expired, {counts['red']} high, "
                      f"{counts['yellow']} soon, {counts['green']} ok, {counts['unknown']} unknown")
                print(f"After:  {after_counts['expired']} expired, {after_counts['red']} high, "
                      f"{after_counts['yellow']} soon, {after_counts['green']} ok, {after_counts['unknown']} unknown")
                print(f"Expired: {counts['expired']} -> {after_counts['expired']}")
                if want_future:
                    from .future import future_test
                    print()
                    print("Future-test (after fix):")
                    future_after = future_test(local_path)
                    _print_future_summary("  After", future_after)
                    from .future import compare_future
                    print()
                    for line in compare_future(future_before, future_after):
                        print(f"  {line}")

        # Future-test log (single check when no fix was applied).
        if want_future and args.future_test_log:
            from .future import render_future_log
            log_path = Path(args.future_test_log)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(
                render_future_log(label, future_before, future_after, as_of),
                encoding="utf-8")
            print(f"\nFuture-test log: {args.future_test_log}")

        # Markdown / HTML reports: after-fix when --fix applied, else before.
        report_findings, report_counts = (after_findings, after_counts) if applied else (findings, counts)
        if args.md:
            Path(args.md).write_text(
                render_markdown(label, report_findings, skipped, as_of, report_counts),
                encoding="utf-8")
            print(f"\nMarkdown report ({'after fix' if applied else 'before fix' if dry_run else 'report'}): {args.md}")
        if args.html:
            Path(args.html).write_text(
                render_html(label, report_findings, skipped, as_of, report_counts),
                encoding="utf-8")
            print(f"HTML report ({'after fix' if applied else 'before fix' if dry_run else 'report'}): {args.html}")
        if args.json:
            import json as _json
            Path(args.json).write_text(
                _json.dumps(render_json(label, report_findings, skipped, as_of, report_counts),
                            indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8")
            print(f"JSON report ({'after fix' if applied else 'before fix' if dry_run else 'report'}): {args.json}")

        # --pr bundle: from the applied diff, or the planned diff.
        # Blast radius / security were measured before the fix above.
        if want_pr:
            from .pr import build_pr_bundle
            pr_path, patch_path = build_pr_bundle(
                args.pr, label, findings, after_findings, counts, after_counts,
                diff, future_before, future_after, blast_groups,
                security_flags, as_of, applied)
            # Future-test log inside the bundle too, when one was run
            # (skip the copy when the log already lives in the bundle).
            if want_future and args.future_test_log:
                log_src = Path(args.future_test_log).resolve()
                log_dst = (Path(args.pr) / "future-test.log").resolve()
                if log_src != log_dst:
                    shutil.copy(args.future_test_log, Path(args.pr) / "future-test.log")
            print(f"\nPR bundle: {pr_path}")
            print(f"Patch: {patch_path}")
            print("Nothing was pushed. Review the bundle, then open the PR yourself.")
        return 0
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
