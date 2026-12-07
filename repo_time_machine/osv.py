"""Real vulnerability data from OSV.dev (v6).

The OSV API (https://api.osv.dev) is free, needs no key, and covers
npm, PyPI, Go modules, RubyGems and Packagist (composer). For every
dependency with an exact (pinned or locked) version, one batched
query returns the real vulnerabilities affecting exactly that
version: CVE/GHSA id, severity, and the version that fixes it.

Rules, by design:
  * Only exact versions are queried. A range ("^4.17.1", ">=1.2")
    is never treated as a version — the report says "not pinned,
    cannot check" instead of guessing which version is installed.
  * Nothing is invented. A package the API does not know, a timeout,
    or no network is reported as "unavailable", never as "clean".
  * Network is best-effort and cached (7 days, ~/.cache). --offline
    skips it entirely. A failure here never breaks the scan.
  * Severity comes from the data: OSV's database_specific severity
    when present, otherwise a CVSS v3 base score computed from the
    published vector (standard CVSS 3.1 formula). CVSS v4 vectors
    are shown but not scored — the formula is long and the label
    from the database is used instead.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

OSV_API = "https://api.osv.dev/v1/querybatch"
CACHE_TTL_SECONDS = 7 * 24 * 3600
MAX_BATCH = 100
MAX_PACKAGES = 500

# OSV ecosystem names.
ECOSYSTEMS = {"npm": "npm", "pypi": "PyPI", "go": "Go", "ruby": "RubyGems",
              "packagist": "Packagist"}

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unknown": 4}


def version_key(version):
    """Comparable key for a version string: numeric components first.

    "v1.2.3" -> (1, 2, 3); "4.17.20" -> (4, 17, 20); "1.0.0-beta.2"
    -> (1, 0, 0). Non-numeric tails are ignored for ordering, which
    is good enough for fixed-version comparisons (a pre-release sorts
    below its release, which the tuple handles only loosely — the
    OSV range check below is the authority, this is only for picking
    the smallest fix).
    """
    parts = []
    for chunk in str(version).strip().lstrip("v").replace("-", ".").split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    return tuple(parts) if parts else (0,)


def _cvss_v3_score(vector):
    """CVSS 3.1 base score from a vector string, or None.

    Standard formula (FIRST CVSS v3.1 specification). Returns the
    score rounded up to one decimal, as the spec requires.
    """
    try:
        fields = {}
        for part in str(vector).split("/"):
            if ":" in part:
                key, value = part.split(":", 1)
                fields[key.strip()] = value.strip()
        av = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}[fields["AV"]]
        ac = {"L": 0.77, "H": 0.44}[fields["AC"]]
        pr = {"N": 0.85, "L": 0.62, "H": 0.27}[fields["PR"]]
        ui = {"N": 0.85, "R": 0.62}[fields["UI"]]
        scope = fields["S"]
        c = {"N": 0.0, "L": 0.22, "H": 0.56}[fields["C"]]
        i = {"N": 0.0, "L": 0.22, "H": 0.56}[fields["I"]]
        a = {"N": 0.0, "L": 0.22, "H": 0.56}[fields["A"]]
    except (KeyError, ValueError):
        return None
    if scope == "U":
        pr = {"N": 0.85, "L": 0.62, "H": 0.27}[fields["PR"]]
    else:
        pr = {"N": 0.85, "L": 0.68, "H": 0.50}[fields["PR"]]
    iss = 1.0 - (1.0 - c) * (1.0 - i) * (1.0 - a)
    exploitability = 8.22 * av * ac * pr * ui
    if scope == "U":
        impact = 6.42 * iss
        base = min(impact + exploitability, 10.0)
    else:
        impact = 7.52 * (iss - 0.029) - 3.25 * (iss * 0.9731 - 0.02) ** 13
        if impact <= 0:
            return 0.0
        base = min(1.08 * (impact + exploitability), 10.0)
    # CVSS "roundup": smallest 1-decimal number >= base (spec epsilon).
    return math.ceil(round(base, 5) * 10) / 10.0


def severity_label(score):
    """CVSS score -> label. None score -> unknown."""
    if score is None:
        return "unknown"
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    if score > 0.0:
        return "low"
    return "unknown"


def _is_version_string(value):
    """Is this `fixed` value a version a user can upgrade to, rather
    than a git commit hash (OSV sometimes lists a 40-hex SHA as the
    fix for the source repo — nobody can `pip install` that)?"""
    if not value or not isinstance(value, str):
        return False
    if re.fullmatch(r"[0-9a-f]{40}", value.strip()):
        return False
    return bool(re.search(r"\d", value))


def _range_affects(version, affected_entry):
    """Does this OSV `affected` entry cover `version`?

    Returns (affected_bool, fixed_version_or_None). Walks the
    `events` list: `introduced` opens the range, `fixed` closes it.
    A version is affected when it is >= introduced and < fixed (or
    there is no fixed event yet — then it is still affected and the
    fix is unknown).
    """
    version_k = version_key(version)
    for range_entry in affected_entry.get("ranges") or []:
        events = range_entry.get("events") or []
        introduced_k = (0,)
        fixed_k = None
        fixed_v = None
        for event in events:
            if "introduced" in event:
                introduced_k = version_key(event["introduced"])
            elif "fixed" in event:
                fixed_k = version_key(event["fixed"])
                fixed_v = event["fixed"]
            elif "limit" in event:
                fixed_k = version_key(event["limit"])
                fixed_v = event["limit"]
        if version_k < introduced_k:
            continue
        if fixed_k is not None and version_k >= fixed_k:
            continue
        # This range covers the version. A commit-hash "fix" is not
        # a version anyone can upgrade to — report no fix for it.
        if fixed_v is not None and not _is_version_string(fixed_v):
            return True, None
        return True, fixed_v
    # No ranges at all: OSV entries without ranges (e.g. withdrawn
    # or ecosystem-wide) are not claimed to affect a version.
    return False, None


def _parse_vuln(vuln, version, name=None, ecosystem=None):
    """One OSV vuln dict -> our record, or None if not affecting.

    The query endpoints already filter by version server-side, so a
    vuln returned for a query affects that version even when the
    response omits the `affected` ranges (querybatch does). When
    ranges ARE present, they are the authority: a version at or past
    the `fixed` event is not affected. `name`/`ecosystem` filter the
    `affected` entries to this package — one advisory can list
    several packages (e.g. lodash and lodash-es).
    """
    affected_list = vuln.get("affected") or []
    if not affected_list:
        # No ranges in this response (querybatch): the API already
        # matched the version — it is affected, fix version unknown
        # from this response (resolved later via /v1/vulns/{id}).
        affected, fixed = True, None
    else:
        affected = False
        fixed = None
        for entry in affected_list:
            pkg = entry.get("package") or {}
            if name and pkg.get("name") and pkg["name"].lower() != name.lower():
                continue
            if ecosystem and pkg.get("ecosystem") and pkg["ecosystem"].lower() != ecosystem.lower():
                continue
            hit, fix = _range_affects(version, entry)
            if hit:
                affected = True
                if fix is not None and (fixed is None or version_key(fix) < version_key(fixed)):
                    fixed = fix
    if not affected:
        return None
    aliases = vuln.get("aliases") or []
    cve = next((a for a in aliases if a.startswith("CVE-")), None)
    display_id = cve or vuln.get("id") or "unknown"
    # Severity: database label first, else CVSS v3 score from vector.
    db_severity = (vuln.get("database_specific") or {}).get("severity")
    db_label = {"critical": "critical", "high": "high", "moderate": "medium",
                "medium": "medium", "low": "low", "important": "high"}.get(
                    str(db_severity).lower()) if db_severity else None
    score = None
    vector = None
    for sev in vuln.get("severity") or []:
        if sev.get("type") == "CVSS_V3":
            vector = sev.get("score")
            score = _cvss_v3_score(vector)
            break
    if db_label:
        label = db_label
    elif score is not None:
        label = severity_label(score)
    else:
        # CVSS v4 only, or no severity at all: say so.
        label = "unknown"
    summary = vuln.get("summary") or ""
    return {
        "id": display_id,
        "osv_id": vuln.get("id"),
        "severity": label,
        "cvss_score": score,
        "cvss_vector": vector,
        "summary": summary,
        "fixed_version": fixed,
    }


def default_cache_path():
    """~/.cache/repo-time-machine/osv.json, or None if unusable."""
    try:
        path = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "repo-time-machine" / "osv.json"
        return path
    except Exception:
        return None


def _load_cache(path):
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _save_cache(path, cache):
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache), encoding="utf-8")
    except Exception:
        pass


def _dedupe_vulns(vulns):
    """OSV can return the same CVE twice (e.g. a GHSA record and a
    PYSEC record aliasing it). Keep one record per CVE id: prefer a
    real version fix, then a known severity, then the highest CVSS."""
    best = {}
    for vuln in vulns:
        key = vuln["id"]
        score = (
            1 if vuln.get("fixed_version") else 0,
            1 if vuln["severity"] != "unknown" else 0,
            vuln.get("cvss_score") or 0.0,
        )
        if key not in best or score > best[key][0]:
            best[key] = (score, vuln)
    deduped = [vuln for _score, vuln in best.values()]
    deduped.sort(key=lambda v: (SEVERITY_ORDER.get(v["severity"], 4), v["id"]))
    return deduped


def _default_post(url, payload_bytes, timeout):
    if payload_bytes is None:
        request = urllib.request.Request(
            url, headers={"User-Agent": "repo-time-machine/0.6"})
    else:
        request = urllib.request.Request(
            url, data=payload_bytes,
            headers={"Content-Type": "application/json", "User-Agent": "repo-time-machine/0.6"},
        )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _enrich_vuln_details(results, versions, cache, post_fn, timeout, max_details=50):
    """querybatch returns minimal vuln objects (id + modified only),
    so severity, summary and the fixed version come from the full
    record at /v1/vulns/{id}, fetched once per vuln id. Best-effort:
    any failure leaves the batch-level record (id only, severity
    unknown). Detail responses are cached like query results."""
    wanted = {}
    for key, result in results.items():
        if result.get("status") != "ok":
            continue
        for vuln in result.get("vulns") or []:
            if vuln.get("osv_id"):
                wanted.setdefault(vuln["osv_id"], []).append((key, vuln))
    for osv_id, uses in list(wanted.items())[:max_details]:
        cache_key = f"vuln:{osv_id}"
        detail = cache.get(cache_key)
        if detail is None:
            detail = None
            for _attempt in range(2):  # flaky network: one retry
                try:
                    detail = post_fn(f"https://api.osv.dev/v1/vulns/{osv_id}", None, timeout)
                    break
                except Exception:
                    detail = None
            if detail is not None:
                cache[cache_key] = detail
        if not isinstance(detail, dict):
            continue
        for key, vuln in uses:
            record = _parse_vuln(detail, versions.get(key, ""),
                                 name=key[1], ecosystem=key[0])
            # Only apply a detail record that is actually this vuln
            # (a wrong-shaped response must never overwrite good data).
            if record is None or record.get("osv_id") != osv_id:
                continue
            vuln["severity"] = record["severity"]
            vuln["cvss_score"] = record["cvss_score"]
            vuln["cvss_vector"] = record["cvss_vector"]
            vuln["summary"] = record["summary"] or vuln.get("summary", "")
            if record.get("fixed_version"):
                vuln["fixed_version"] = record["fixed_version"]
            if record["id"] != vuln["id"]:
                vuln["id"] = record["id"]


def query_osv(packages, offline=False, cache_path="default", timeout=10, post=None):
    """Query OSV.dev for a list of exact-version packages.

    packages: [{ecosystem, name, version}] with OSV ecosystem names
    ("npm", "PyPI", "Go", "RubyGems"). Returns a dict keyed by
    (ecosystem, name, version) -> {"status": "ok" | "unavailable",
    "vulns": [...], "counts": {"critical": n, ...}}.

    Never raises. Network failure marks the affected packages
    "unavailable". `post` is injectable for tests.
    """
    results = {}
    wanted = []
    seen = set()
    for pkg in packages:
        key = (pkg.get("ecosystem"), pkg.get("name"), pkg.get("version"))
        if None in key or key in seen:
            continue
        seen.add(key)
        wanted.append(pkg)
    capped = wanted[MAX_PACKAGES:]
    wanted = wanted[:MAX_PACKAGES]
    if offline or not wanted:
        for pkg in wanted:
            key = (pkg["ecosystem"], pkg["name"], pkg["version"])
            results[key] = {"status": "unavailable", "vulns": [], "counts": {},
                            "reason": "offline" if offline else "no packages"}
        for pkg in capped:
            key = (pkg["ecosystem"], pkg["name"], pkg["version"])
            results[key] = {"status": "capped", "vulns": [], "counts": {},
                            "reason": "package cap reached"}
        return results

    cache_file = default_cache_path() if cache_path == "default" else cache_path
    cache = _load_cache(cache_file)
    now = time.time()
    to_query = []
    for pkg in wanted:
        key = (pkg["ecosystem"], pkg["name"], pkg["version"])
        cache_key = hashlib.sha256(json.dumps(key).encode()).hexdigest()
        entry = cache.get(cache_key)
        if entry and now - entry.get("fetched_at", 0) < CACHE_TTL_SECONDS:
            results[key] = entry["result"]
        else:
            to_query.append((pkg, cache_key))

    post_fn = post or _default_post
    for start in range(0, len(to_query), MAX_BATCH):
        chunk = to_query[start:start + MAX_BATCH]
        payload = {"queries": [
            {"package": {"name": pkg["name"], "ecosystem": pkg["ecosystem"]},
             "version": pkg["version"]}
            for pkg, _ in chunk
        ]}
        response = None
        last_error = None
        for _attempt in range(3):
            try:
                response = post_fn(OSV_API, json.dumps(payload).encode("utf-8"), timeout)
                break
            except Exception as exc:  # noqa: BLE001 - network is best-effort
                last_error = exc
                response = None
        if response is None:
            # The batch failed as a whole (flaky network, or one bad
            # query poisoning the batch): fall back to one query per
            # package so a single failure cannot sink the rest.
            for pkg, cache_key in chunk:
                key = (pkg["ecosystem"], pkg["name"], pkg["version"])
                single = None
                single_error = None
                for _attempt in range(2):
                    try:
                        single = post_fn(
                            "https://api.osv.dev/v1/query",
                            json.dumps({"package": {"name": pkg["name"],
                                                   "ecosystem": pkg["ecosystem"]},
                                      "version": pkg["version"]}).encode("utf-8"),
                            timeout)
                        break
                    except Exception as exc:  # noqa: BLE001
                        single_error = exc
                        single = None
                if single is None:
                    results[key] = {"status": "unavailable", "vulns": [], "counts": {},
                                    "reason": f"OSV request failed: {single_error}"}
                    continue
                vulns = []
                for vuln in single.get("vulns") or []:
                    record = _parse_vuln(vuln, pkg["version"],
                                         name=pkg["name"], ecosystem=pkg["ecosystem"])
                    if record is not None:
                        vulns.append(record)
                vulns = _dedupe_vulns(vulns)
                counts = {}
                for vuln in vulns:
                    counts[vuln["severity"]] = counts.get(vuln["severity"], 0) + 1
                result = {"status": "ok", "vulns": vulns, "counts": counts}
                results[key] = result
                cache[cache_key] = {"fetched_at": now, "result": result}
            continue
        for (pkg, cache_key), item in zip(chunk, response.get("results") or []):
            key = (pkg["ecosystem"], pkg["name"], pkg["version"])
            vulns = []
            for vuln in item.get("vulns") or []:
                record = _parse_vuln(vuln, pkg["version"],
                                     name=pkg["name"], ecosystem=pkg["ecosystem"])
                if record is not None:
                    vulns.append(record)
            vulns = _dedupe_vulns(vulns)
            counts = {}
            for vuln in vulns:
                counts[vuln["severity"]] = counts.get(vuln["severity"], 0) + 1
            result = {"status": "ok", "vulns": vulns, "counts": counts}
            results[key] = result
            cache[cache_key] = {"fetched_at": now, "result": result}
    versions = {(pkg["ecosystem"], pkg["name"], pkg["version"]): pkg["version"]
                for pkg in wanted}
    try:
        _enrich_vuln_details(results, versions, cache, post_fn, timeout)
    except Exception:
        pass  # enrichment is a nice-to-have, never fatal
    # Recompute severity counts now that enrichment filled them in.
    # Enrichment can also resolve two records to the same CVE id —
    # dedupe again so each CVE is counted once.
    for result in results.values():
        if result.get("status") != "ok":
            continue
        result["vulns"] = _dedupe_vulns(result.get("vulns") or [])
        counts = {}
        for vuln in result.get("vulns") or []:
            counts[vuln["severity"]] = counts.get(vuln["severity"], 0) + 1
        result["counts"] = counts
    for pkg in capped:
        key = (pkg["ecosystem"], pkg["name"], pkg["version"])
        results[key] = {"status": "capped", "vulns": [], "counts": {},
                        "reason": "package cap reached"}
    _save_cache(cache_file, cache)
    return results


def summarize_osv(results):
    """Totals across query_osv results: packages checked/vulnerable, CVEs by severity."""
    totals = {"packages_checked": 0, "packages_vulnerable": 0, "packages_unavailable": 0,
              "packages_capped": 0,
              "vulns_total": 0, "critical": 0, "high": 0, "medium": 0, "low": 0, "unknown": 0}
    for result in results.values():
        if result.get("status") == "ok":
            totals["packages_checked"] += 1
            if result.get("vulns"):
                totals["packages_vulnerable"] += 1
            for severity, count in (result.get("counts") or {}).items():
                totals["vulns_total"] += count
                if severity in totals:
                    totals[severity] += count
        else:
            totals["packages_unavailable"] += 1
            if result.get("status") == "capped":
                totals["packages_capped"] += 1
    return totals
