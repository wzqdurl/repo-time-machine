"""Unit tests for repo-time-machine. Standard library unittest only.

Run:  python3 -m unittest discover -s tests -v
"""
import tempfile
import unittest
from datetime import date
from pathlib import Path

from repo_time_machine.detect import Finding, detect
from repo_time_machine.eol import lookup, lookup_action
from repo_time_machine.fix import plan_fixes
from repo_time_machine.mega import MegaParams, run_mega_audit
from repo_time_machine.report import render_html, render_markdown, risk_for, sort_for_migration
from repo_time_machine.security import security_flags

AS_OF = date(2026, 12, 5)


def _finding(name, current, eol, known=True):
    return Finding("runtime", name, current, "test", eol, known, "", "")


class TestEolTables(unittest.TestCase):
    def test_node_20_eol(self):
        eol, _note, known = lookup("node", "20")
        self.assertTrue(known)
        self.assertEqual(eol, date(2026, 4, 30))

    def test_node_22_eol(self):
        eol, _note, known = lookup("node", "22")
        self.assertEqual(eol, date(2027, 4, 30))

    def test_python_310_eol(self):
        eol, _note, known = lookup("python", "3.10")
        self.assertEqual(eol, date(2026, 10, 1))

    def test_python_39_is_expired_by_dec_2026(self):
        eol, _note, known = lookup("python", "3.9")
        self.assertTrue(known)
        self.assertLess(eol, AS_OF)

    def test_unknown_version_is_not_invented(self):
        eol, _note, known = lookup("node", "99")
        self.assertFalse(known)
        self.assertIsNone(eol)

    def test_go_126_has_no_fixed_eol(self):
        eol, note, known = lookup("go", "1.26")
        self.assertTrue(known)  # in the table, deliberately
        self.assertIsNone(eol)  # but with no fixed date
        self.assertIn("two latest", note)

    def test_checkout_v3_retired(self):
        eol, _note, known = lookup_action("actions/checkout", "3")
        self.assertTrue(known)
        self.assertEqual(eol, date(2024, 11, 12))

    def test_unknown_action_is_not_invented(self):
        eol, _note, known = lookup_action("actions/checkout", "99")
        self.assertFalse(known)
        self.assertIsNone(eol)


class TestRisk(unittest.TestCase):
    def test_expired(self):
        self.assertEqual(risk_for(_finding("Node.js", "18", date(2025, 4, 30)), AS_OF), "expired")

    def test_red_under_180_days(self):
        # Python 3.10 EOL 2026-10-01 was 65 days before AS_OF -> expired, so use a future one.
        self.assertEqual(risk_for(_finding("X", "1", date(2027, 3, 1)), AS_OF), "red")

    def test_yellow_under_365_days(self):
        self.assertEqual(risk_for(_finding("X", "1", date(2027, 9, 1)), AS_OF), "yellow")

    def test_green_over_365_days(self):
        self.assertEqual(risk_for(_finding("X", "1", date(2028, 4, 30)), AS_OF), "green")

    def test_unknown_when_no_date(self):
        self.assertEqual(risk_for(_finding("X", "1", None, known=False), AS_OF), "unknown")
        self.assertEqual(risk_for(_finding("X", "1", None, known=True), AS_OF), "unknown")


class TestMigrationOrder(unittest.TestCase):
    def test_earliest_eol_first_unknown_last(self):
        findings = [
            _finding("Python", "3.11", date(2027, 10, 31)),
            _finding("Node.js", "20", date(2026, 4, 30)),
            _finding("Mystery", "1", None, known=False),
            _finding("Node.js", "22", date(2027, 4, 30)),
        ]
        ordered = sort_for_migration(findings, AS_OF)
        self.assertEqual([f.current for f in ordered], ["20", "22", "3.11", "1"])

    def test_same_runtime_pinned_in_three_places_is_one_migration(self):
        from repo_time_machine.report import migration_groups
        findings = [
            Finding("runtime", "Node.js", "18", "package.json", date(2025, 4, 30), True, "", ""),
            Finding("runtime", "Node.js", "18", ".nvmrc", date(2025, 4, 30), True, "", ""),
            Finding("base-image", "node:18-alpine", "18", "Dockerfile", date(2025, 4, 30), True, "", ""),
            Finding("runtime", "Python", "3.9", "pyproject.toml", date(2025, 10, 31), True, "", ""),
        ]
        groups = migration_groups(findings, AS_OF)
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0]["finding"].name, "Node.js")
        self.assertEqual(groups[0]["sources"], ["package.json", ".nvmrc", "Dockerfile"])


class TestDetectors(unittest.TestCase):
    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def test_package_json_engines_node(self):
        root = self._repo({"package.json": '{"engines": {"node": ">=18"}, "dependencies": {"express": "^4.19.0"}}'})
        findings, _skipped = detect(root)
        node = [f for f in findings if f.name == "Node.js"]
        self.assertEqual(len(node), 1)
        self.assertEqual(node[0].current, "18")
        self.assertEqual(node[0].eol, date(2025, 4, 30))
        self.assertIn("express", [f.name for f in findings if f.kind == "dependency"])

    def test_nvmrc_and_python_version(self):
        root = self._repo({".nvmrc": "20\n", ".python-version": "3.10\n"})
        findings, _skipped = detect(root)
        by_name = {f.name: f for f in findings}
        self.assertEqual(by_name["Node.js"].current, "20")
        self.assertEqual(by_name["Python"].current, "3.10")

    def test_pyproject_requires_python(self):
        root = self._repo({"pyproject.toml": '[project]\nname = "demo"\nrequires-python = ">=3.9"\ndependencies = ["requests>=2.0"]\n'})
        findings, _skipped = detect(root)
        python = [f for f in findings if f.name == "Python"]
        self.assertEqual(len(python), 1)
        self.assertEqual(python[0].current, "3.9")
        self.assertEqual(python[0].eol, date(2025, 10, 31))

    def test_go_mod(self):
        root = self._repo({"go.mod": "module example.com/demo\n\ngo 1.23\n"})
        findings, _skipped = detect(root)
        go = [f for f in findings if f.name == "Go"]
        self.assertEqual(len(go), 1)
        self.assertEqual(go[0].eol, date(2025, 8, 12))

    def test_dockerfile_node_base_image(self):
        root = self._repo({"Dockerfile": "FROM node:18-alpine\nWORKDIR /app\n"})
        findings, _skipped = detect(root)
        images = [f for f in findings if f.kind == "base-image"]
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].name, "node:18-alpine")
        self.assertEqual(images[0].current, "18")
        self.assertEqual(images[0].eol, date(2025, 4, 30))

    def test_workflow_checkout_v3_and_runner(self):
        root = self._repo({".github/workflows/ci.yml": (
            "jobs:\n  test:\n    runs-on: ubuntu-22.04\n"
            "    steps:\n      - uses: actions/checkout@v3\n"
            "      - uses: actions/setup-node@v4\n")})
        findings, _skipped = detect(root)
        actions = {f.name: f for f in findings if f.kind == "action"}
        self.assertEqual(actions["actions/checkout"].eol, date(2024, 11, 12))
        self.assertEqual(actions["actions/setup-node"].eol, date(2026, 9, 23))
        runners = [f for f in findings if f.kind == "runner"]
        self.assertEqual(len(runners), 1)
        self.assertEqual(runners[0].eol, date(2027, 4, 17))

    def test_empty_repo_yields_no_findings(self):
        root = self._repo({"README.md": "# hello\n"})
        findings, skipped = detect(root)
        self.assertEqual(findings, [])
        self.assertEqual(skipped, [])


class TestReports(unittest.TestCase):
    def test_markdown_sorted_and_contains_risk(self):
        findings = [
            _finding("Python", "3.11", date(2027, 10, 31)),
            _finding("Node.js", "18", date(2025, 4, 30)),
        ]
        from repo_time_machine.report import summary_counts
        md = render_markdown("demo", findings, [], AS_OF, summary_counts(findings, AS_OF))
        self.assertIn("Node.js 18", md)
        self.assertIn("EXPIRED", md)
        # Migration order: Node 18 (2025) before Python 3.11 (2027).
        self.assertLess(md.index("1. **Node.js 18**"), md.index("2. **Python 3.11**"))

    def test_html_is_self_contained_offline(self):
        findings = [_finding("Node.js", "20", date(2026, 4, 30))]
        from repo_time_machine.report import summary_counts
        html_doc = render_html("demo", findings, [], AS_OF, summary_counts(findings, AS_OF))
        self.assertIn("<!DOCTYPE html>", html_doc)
        self.assertIn("Node.js", html_doc)
        # No external resources: no script/link/img src, no http(s) URLs
        # except the textual SOURCES note (which contains no link).
        self.assertNotIn("<script", html_doc)
        self.assertNotIn("<link", html_doc)
        self.assertNotIn("https://", html_doc)
        self.assertNotIn("http://", html_doc)


class TestEolV2(unittest.TestCase):
    def test_checkout_v7_is_current_major(self):
        eol, note, known = lookup_action("actions/checkout", "7")
        self.assertTrue(known)
        self.assertIsNone(eol)  # current major: no retirement date
        self.assertIn("v7.0.1", note)
        self.assertIn("2026-07-20", note)

    def test_setup_python_v5_retired_with_node20(self):
        eol, _note, known = lookup_action("actions/setup-python", "5")
        self.assertTrue(known)
        self.assertEqual(eol, date(2026, 9, 23))

    def test_setup_node_v7_is_current_major(self):
        eol, note, known = lookup_action("actions/setup-node", "7")
        self.assertTrue(known)
        self.assertIsNone(eol)
        self.assertIn("v7.2.0", note)

    def test_fix_targets_are_verified_current_majors(self):
        from repo_time_machine.eol import fix_target_for_action
        self.assertEqual(fix_target_for_action("actions/checkout"), "7")
        self.assertEqual(fix_target_for_action("actions/setup-node"), "7")
        self.assertEqual(fix_target_for_action("actions/setup-python"), "7")
        self.assertEqual(fix_target_for_action("actions/setup-go"), "7")
        self.assertEqual(fix_target_for_action("actions/cache"), "6")
        self.assertEqual(fix_target_for_action("actions/upload-artifact"), "7")
        self.assertIsNone(fix_target_for_action("actions/download-artifact"))


class TestFix(unittest.TestCase):
    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def _demo_like(self):
        workflow = ("jobs:\n  watch:\n    runs-on: ubuntu-latest\n"
                    "    steps:\n      - uses: actions/checkout@v4\n")
        return self._repo({
            ".github/workflows/vigilante.yml": workflow,
            ".github/workflows/vigilante-muse.yml": workflow,
            "requirements.txt": "discord.py==2.7.1\npython-telegram-bot==21.6\n",
        })

    def _old_stack(self):
        return self._repo({
            "package.json": '{"engines": {"node": ">=18"}, "dependencies": {}}',
            ".nvmrc": "18\n",
            "Dockerfile": "FROM node:18-alpine\n",
            ".python-version": "3.9\n",
            "pyproject.toml": '[project]\nname = "demo"\nrequires-python = ">=3.9"\n',
            ".github/workflows/ci.yml": (
                "jobs:\n  test:\n    runs-on: ubuntu-22.04\n"
                "    steps:\n      - uses: actions/checkout@v3\n"
                "      - uses: actions/setup-node@v4\n"
                "      - uses: actions/setup-python@v4\n"),
            "go.mod": "module example.com/demo\n\ngo 1.23\n",
        })

    def _plan(self, root):
        from repo_time_machine.fix import plan_fixes
        findings, _skipped = detect(root)
        return plan_fixes(root, findings, AS_OF), findings

    def test_dry_run_writes_nothing(self):
        from repo_time_machine.fix import render_diff
        root = self._demo_like()
        edits, _findings = self._plan(root)
        self.assertEqual(len(edits), 2)
        diff = render_diff(edits)
        self.assertIn("-      - uses: actions/checkout@v4", diff)
        self.assertIn("+      - uses: actions/checkout@v7", diff)
        self.assertIn("a/.github/workflows/vigilante.yml", diff)
        # Nothing was written: the files still say v4.
        self.assertIn("@v4", (root / ".github/workflows/vigilante.yml").read_text())

    def test_fix_upgrades_checkout_v4_to_v7(self):
        from repo_time_machine.fix import apply_edits
        root = self._demo_like()
        edits, _findings = self._plan(root)
        self.assertEqual(apply_edits(root, edits), 2)
        for name in ("vigilante.yml", "vigilante-muse.yml"):
            text = (root / ".github/workflows" / name).read_text()
            self.assertIn("actions/checkout@v7", text)
            self.assertNotIn("actions/checkout@v4", text)

    def test_fix_is_idempotent(self):
        from repo_time_machine.fix import apply_edits
        root = self._demo_like()
        edits, _findings = self._plan(root)
        apply_edits(root, edits)
        edits2, _findings2 = self._plan(root)
        self.assertEqual(edits2, [])

    def test_fix_upgrades_node_18_to_24_everywhere(self):
        from repo_time_machine.fix import apply_edits
        root = self._old_stack()
        edits, _findings = self._plan(root)
        apply_edits(root, edits)
        self.assertIn('"node": ">=24"', (root / "package.json").read_text())
        self.assertEqual((root / ".nvmrc").read_text(), "24\n")
        self.assertIn("FROM node:24-alpine", (root / "Dockerfile").read_text())

    def test_fix_upgrades_python_39_to_313_and_skips_upper_bound(self):
        from repo_time_machine.fix import apply_edits
        root = self._old_stack()
        edits, _findings = self._plan(root)
        apply_edits(root, edits)
        self.assertEqual((root / ".python-version").read_text(), "3.13\n")
        self.assertIn('requires-python = ">=3.13"', (root / "pyproject.toml").read_text())
        # A range with an upper bound is ambiguous: left untouched.
        root2 = self._repo({"pyproject.toml":
                            '[project]\nname = "demo"\nrequires-python = ">=3.9,<3.12"\n'})
        edits2, _findings2 = self._plan(root2)
        self.assertEqual(edits2, [])

    def test_fix_upgrades_ubuntu_runner_2204_to_2404(self):
        from repo_time_machine.fix import apply_edits
        root = self._old_stack()
        edits, _findings = self._plan(root)
        apply_edits(root, edits)
        text = (root / ".github/workflows/ci.yml").read_text()
        self.assertIn("runs-on: ubuntu-24.04", text)
        self.assertNotIn("ubuntu-22.04", text)
        self.assertIn("actions/checkout@v7", text)
        self.assertIn("actions/setup-node@v7", text)
        self.assertIn("actions/setup-python@v7", text)

    def test_fix_leaves_unknown_items_untouched(self):
        from repo_time_machine.fix import apply_edits
        root = self._old_stack()
        edits, _findings = self._plan(root)
        apply_edits(root, edits)
        # Go has no unambiguous target (1.26 vs 1.27): untouched.
        self.assertIn("go 1.23", (root / "go.mod").read_text())
        # Individual packages are never fixed.
        root2 = self._demo_like()
        edits2, _findings2 = self._plan(root2)
        apply_edits(root2, edits2)
        self.assertIn("discord.py==2.7.1", (root2 / "requirements.txt").read_text())
        self.assertIn("runs-on: ubuntu-latest",
                      (root2 / ".github/workflows/vigilante.yml").read_text())

    def test_rescan_after_fix_shows_fewer_expired(self):
        from repo_time_machine.fix import apply_edits
        from repo_time_machine.report import summary_counts
        root = self._demo_like()
        edits, before = self._plan(root)
        self.assertEqual(summary_counts(before, AS_OF)["expired"], 2)
        apply_edits(root, edits)
        after, _skipped = detect(root)
        self.assertEqual(summary_counts(after, AS_OF)["expired"], 0)

    def test_fix_refuses_github_url(self):
        from repo_time_machine.cli import main
        with self.assertRaises(SystemExit):
            main(["https://github.com/demo-repo", "--fix", "--offline"])
        with self.assertRaises(SystemExit):
            main(["demo-repo", "--dry-run", "--offline"])


class TestFutureTest(unittest.TestCase):
    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def test_compile_passes_good_py_and_fails_bad_py_with_error(self):
        from repo_time_machine.future import compile_check
        root = self._repo({
            "good.py": "def hello():\n    return 1\n",
            "bad.py": "def broken(:\n    return 1\n",
        })
        result = compile_check(root)
        self.assertEqual(result["py"]["checked"], 2)
        self.assertEqual(result["py"]["passed"], 1)
        self.assertEqual(len(result["py"]["failed"]), 1)
        self.assertEqual(result["py"]["failed"][0]["file"], "bad.py")
        self.assertIn("SyntaxError", result["py"]["failed"][0]["error"])

    def test_compile_skips_git_contents(self):
        from repo_time_machine.future import compile_check
        root = self._repo({
            ".git/hooks/bad.py": "def broken(:\n",
            "ok.py": "x = 1\n",
        })
        result = compile_check(root)
        self.assertEqual(result["py"]["checked"], 1)
        self.assertEqual(result["py"]["passed"], 1)

    def test_node_check_passes_good_js(self):
        import shutil
        if not shutil.which("node"):
            self.skipTest("node not installed")
        from repo_time_machine.future import compile_check
        root = self._repo({"app.js": "const x = 1;\nconsole.log(x);\n"})
        result = compile_check(root)
        self.assertTrue(result["js"]["node_available"])
        self.assertEqual(result["js"]["checked"], 1)
        self.assertEqual(result["js"]["passed"], 1)

    def test_node_check_error_names_the_syntax_error(self):
        import shutil
        if not shutil.which("node"):
            self.skipTest("node not installed")
        from repo_time_machine.future import compile_check
        root = self._repo({"bad.js": "const broken = ;\n"})
        result = compile_check(root)
        self.assertEqual(len(result["js"]["failed"]), 1)
        # Not the "Node.js vX" version banner node prints last.
        self.assertIn("SyntaxError", result["js"]["failed"][0]["error"])
        self.assertNotIn("Node.js v", result["js"]["failed"][0]["error"])

    def test_no_test_files_means_no_suites(self):
        from repo_time_machine.future import detect_test_suites
        root = self._repo({"app.py": "x = 1\n"})
        self.assertEqual(detect_test_suites(root), [])

    def test_test_files_without_pytest_report_runner_missing(self):
        from repo_time_machine.future import _pytest_available, detect_test_suites
        root = self._repo({"tests/test_x.py": "def test_a():\n    assert True\n"})
        suites = detect_test_suites(root)
        self.assertTrue(any(s["kind"] == "pytest" for s in suites))
        pytest_suite = next(s for s in suites if s["kind"] == "pytest")
        # Honest either way: runnable must match reality.
        self.assertEqual(pytest_suite["runnable"], _pytest_available())
        if not _pytest_available():
            self.assertIn("not installed", pytest_suite["reason"])
            self.assertTrue(any(s["kind"] == "unittest" and s["runnable"]
                                for s in suites))

    def test_unittest_suite_actually_runs_and_passes(self):
        from repo_time_machine.future import detect_test_suites, run_test_suite
        root = self._repo({"tests/test_x.py": (
            "import unittest\n\n\nclass TestX(unittest.TestCase):\n"
            "    def test_a(self):\n        self.assertTrue(True)\n")})
        suites = detect_test_suites(root)
        runnable = [s for s in suites if s["runnable"]]
        self.assertTrue(runnable)
        result = run_test_suite(root, runnable[0])
        self.assertTrue(result["ran"])
        self.assertTrue(result["passed"])

    def test_future_test_before_after_comparison(self):
        from repo_time_machine.future import compare_future, future_test
        root = self._repo({"a.py": "x = 1\n"})
        before = future_test(root)
        after = future_test(root)
        lines = compare_future(before, after)
        self.assertIn("py: 1/1 compiled before -> 1/1 compiled after", lines)

    def test_cli_future_test_prints_evidence(self):
        import io
        from contextlib import redirect_stdout
        from repo_time_machine.cli import main
        root = self._repo({"a.py": "x = 1\n"})
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(root), "--offline", "--future-test"]), 0)
        out = buf.getvalue()
        self.assertIn("compiled OK", out)
        self.assertIn("test suite: none found", out)


class TestBlastRadius(unittest.TestCase):
    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def test_node_18_pinned_in_three_files(self):
        from repo_time_machine.blast import blast_radius
        root = self._repo({
            "package.json": '{"engines": {"node": ">=18"}, "dependencies": {}}',
            ".nvmrc": "18\n",
            "Dockerfile": "FROM node:18-alpine\n",
            ".github/workflows/ci.yml": (
                "jobs:\n  test:\n    runs-on: ubuntu-latest\n"
                "    steps:\n      - uses: actions/checkout@v3\n"),
        })
        findings, _skipped = detect(root)
        groups = blast_radius(root, findings)
        node = next(g for g in groups if g["finding"].name == "Node.js")
        self.assertEqual(node["file_count"], 3)
        self.assertEqual(node["ref_count"], 3)
        self.assertEqual(
            sorted(node["files"]),
            [".nvmrc", "Dockerfile", "package.json"])

    def test_action_refs_carry_file_and_line(self):
        from repo_time_machine.blast import blast_radius
        root = self._repo({
            ".github/workflows/a.yml": "jobs:\n  x:\n    steps:\n      - uses: actions/checkout@v4\n",
            ".github/workflows/b.yml": "jobs:\n  y:\n    steps:\n      - uses: actions/checkout@v4\n",
        })
        findings, _skipped = detect(root)
        groups = blast_radius(root, findings)
        checkout = next(g for g in groups
                        if g["finding"].name == "actions/checkout")
        self.assertEqual(checkout["file_count"], 2)
        self.assertEqual(checkout["ref_count"], 2)
        self.assertTrue(all(lineno == 4 for _rel, lineno, _line in checkout["refs"]))

    def test_unknown_items_are_not_in_blast_radius(self):
        from repo_time_machine.blast import blast_radius
        root = self._repo({"requirements.txt": "discord.py==2.7.1\n"})
        findings, _skipped = detect(root)
        self.assertEqual(blast_radius(root, findings), [])


class TestSecurity(unittest.TestCase):
    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def test_expired_runtime_flag_merged_across_files(self):
        from repo_time_machine.security import security_flags
        root = self._repo({
            ".nvmrc": "18\n",
            "package.json": '{"engines": {"node": ">=18"}}',
        })
        findings, _skipped = detect(root)
        flags = security_flags(root, findings, AS_OF)
        node_flags = [f for f in flags
                      if f["title"] == "Node.js 18 is past end of life"]
        self.assertEqual(len(node_flags), 1)
        self.assertIn(".nvmrc", node_flags[0]["source"])
        self.assertIn("package.json", node_flags[0]["source"])

    def test_expired_runtime_flags_no_security_patches(self):
        from repo_time_machine.security import security_flags
        root = self._repo({".nvmrc": "18\n"})
        findings, _skipped = detect(root)
        flags = security_flags(root, findings, AS_OF)
        self.assertTrue(any(f["severity"] == "high" and "security fixes" in f["detail"]
                            for f in flags))

    def test_pull_request_target_with_old_checkout_is_critical(self):
        from repo_time_machine.security import security_flags
        root = self._repo({".github/workflows/ci.yml": (
            "on:\n  pull_request_target:\n    types: [opened]\n"
            "jobs:\n  test:\n    runs-on: ubuntu-latest\n"
            "    steps:\n      - uses: actions/checkout@v4\n")})
        findings, _skipped = detect(root)
        flags = security_flags(root, findings, AS_OF)
        critical = [f for f in flags if f["severity"] == "critical"]
        self.assertEqual(len(critical), 1)
        self.assertIn("pull_request_target", critical[0]["title"])
        self.assertIn("2026-06-18", critical[0]["citation"])

    def test_pull_request_target_with_v7_is_only_a_review_note(self):
        from repo_time_machine.security import security_flags
        root = self._repo({".github/workflows/ci.yml": (
            "on:\n  pull_request_target:\n    types: [opened]\n"
            "jobs:\n  test:\n    runs-on: ubuntu-latest\n"
            "    steps:\n      - uses: actions/checkout@v7\n")})
        findings, _skipped = detect(root)
        flags = security_flags(root, findings, AS_OF)
        self.assertFalse(any(f["severity"] == "critical" for f in flags))
        self.assertTrue(any(f["severity"] == "medium" for f in flags))

    def test_nothing_expired_and_no_triggers_means_no_flags(self):
        from repo_time_machine.security import security_flags
        root = self._repo({".nvmrc": "24\n"})
        findings, _skipped = detect(root)
        self.assertEqual(security_flags(root, findings, AS_OF), [])


class TestPR(unittest.TestCase):
    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def _demo_like(self):
        workflow = ("jobs:\n  watch:\n    runs-on: ubuntu-latest\n"
                    "    steps:\n      - uses: actions/checkout@v4\n")
        return self._repo({
            ".github/workflows/vigilante.yml": workflow,
            ".github/workflows/vigilante-muse.yml": workflow,
            "requirements.txt": "discord.py==2.7.1\n",
        })

    def _bundle_inputs(self, root):
        from repo_time_machine.blast import blast_radius
        from repo_time_machine.fix import apply_edits, plan_fixes, render_diff
        from repo_time_machine.report import summary_counts
        from repo_time_machine.security import security_flags
        before, _skipped = detect(root)
        edits = plan_fixes(root, before, AS_OF)
        diff = render_diff(edits)
        apply_edits(root, edits)
        after, _skipped2 = detect(root)
        return {
            "before": before, "after": after,
            "counts_before": summary_counts(before, AS_OF),
            "counts_after": summary_counts(after, AS_OF),
            "diff": diff,
            "blast": blast_radius(root, before),
            "security": security_flags(root, before, AS_OF),
        }

    def test_pr_bundle_writes_pr_md_and_patch(self):
        from repo_time_machine.pr import build_pr_bundle
        root = self._demo_like()
        data = self._bundle_inputs(root)
        out = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(out, ignore_errors=True))
        pr_path, patch_path = build_pr_bundle(
            out, "demo", data["before"], data["after"],
            data["counts_before"], data["counts_after"], data["diff"],
            None, None, data["blast"], data["security"], AS_OF, True)
        self.assertTrue(pr_path.exists())
        self.assertTrue(patch_path.exists())
        text = pr_path.read_text()
        self.assertIn("Expired: **2 → 0**", text)
        self.assertIn("Blast radius", text)
        self.assertIn("Security", text)
        self.assertIn("Future-test evidence", text)
        self.assertIn("Checklist before merging", text)

    def test_pr_changed_files_have_no_b_prefix(self):
        from repo_time_machine.pr import build_pr_bundle
        root = self._demo_like()
        data = self._bundle_inputs(root)
        out = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(out, ignore_errors=True))
        pr_path, _patch = build_pr_bundle(
            out, "demo", data["before"], data["after"],
            data["counts_before"], data["counts_after"], data["diff"],
            None, None, data["blast"], data["security"], AS_OF, True)
        text = pr_path.read_text()
        self.assertNotIn("b/.github", text)
        self.assertIn("- `.github/workflows/vigilante.yml`", text)

    def test_patch_file_is_the_exact_diff(self):
        from repo_time_machine.pr import build_pr_bundle
        root = self._demo_like()
        data = self._bundle_inputs(root)
        out = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(out, ignore_errors=True))
        _pr, patch_path = build_pr_bundle(
            out, "demo", data["before"], data["after"],
            data["counts_before"], data["counts_after"], data["diff"],
            None, None, data["blast"], data["security"], AS_OF, True)
        self.assertEqual(patch_path.read_text(), data["diff"])
        self.assertIn("actions/checkout@v7", patch_path.read_text())

    def test_cli_pr_dry_run_writes_bundle_without_applying(self):
        import io
        from contextlib import redirect_stdout
        from repo_time_machine.cli import main
        root = self._demo_like()
        prdir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(prdir, ignore_errors=True))
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(root), "--offline", "--dry-run",
                                   "--pr", str(prdir)]), 0)
        self.assertTrue((prdir / "PR.md").exists())
        self.assertTrue((prdir / "changes.patch").exists())
        # Dry run wrote nothing: the repo still says v4.
        self.assertIn("actions/checkout@v4",
                      (root / ".github/workflows/vigilante.yml").read_text())
        self.assertIn("NOT applied yet", (prdir / "PR.md").read_text())


class TestRuby(unittest.TestCase):
    """v4: Ruby is the fifth ecosystem. Dates verified against
    endoflife.date/api/ruby.json (fetched 2026-12-07)."""

    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def test_ruby_31_eol(self):
        eol, _note, known = lookup("ruby", "3.1")
        self.assertTrue(known)
        self.assertEqual(eol, date(2025, 3, 26))

    def test_ruby_32_eol(self):
        eol, _note, known = lookup("ruby", "3.2")
        self.assertEqual(eol, date(2026, 3, 31))

    def test_ruby_34_is_supported_to_2028(self):
        eol, _note, known = lookup("ruby", "3.4")
        self.assertTrue(known)
        self.assertEqual(eol, date(2028, 3, 31))

    def test_unknown_ruby_is_not_invented(self):
        eol, _note, known = lookup("ruby", "9.9")
        self.assertFalse(known)
        self.assertIsNone(eol)

    def test_ruby_version_file_is_detected(self):
        root = self._repo({".ruby-version": "3.1.0\n"})
        findings, _skipped = detect(root)
        ruby = [f for f in findings if f.name == "Ruby"]
        self.assertEqual(len(ruby), 1)
        self.assertEqual(ruby[0].current, "3.1.0")
        self.assertEqual(ruby[0].eol, date(2025, 3, 26))
        self.assertEqual(risk_for(ruby[0], AS_OF), "expired")

    def test_gemfile_ruby_line_and_gems(self):
        root = self._repo({"Gemfile": 'source "https://rubygems.org"\n\nruby "3.2.0"\n\ngem "rails", "~> 7.1"\n'})
        findings, _skipped = detect(root)
        ruby = [f for f in findings if f.name == "Ruby"]
        self.assertEqual(len(ruby), 1)
        self.assertEqual(ruby[0].eol, date(2026, 3, 31))
        rails = [f for f in findings if f.kind == "dependency" and f.name == "rails"]
        self.assertEqual(len(rails), 1)
        self.assertFalse(rails[0].eol_known)  # gems are listed, never dated

    def test_dockerfile_from_ruby(self):
        root = self._repo({"Dockerfile": "FROM ruby:3.1-slim\n"})
        findings, _skipped = detect(root)
        ruby = [f for f in findings if f.kind == "base-image"]
        self.assertEqual(len(ruby), 1)
        self.assertEqual(ruby[0].name, "ruby:3.1-slim")
        self.assertEqual(ruby[0].eol, date(2025, 3, 26))

    def test_ruby_34_is_green(self):
        root = self._repo({".ruby-version": "3.4.1\n"})
        findings, _skipped = detect(root)
        ruby = [f for f in findings if f.name == "Ruby"]
        self.assertEqual(risk_for(ruby[0], AS_OF), "green")


class TestJsonReport(unittest.TestCase):
    """v4: --json gives CI a machine-readable report."""

    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def test_render_json_structure(self):
        from repo_time_machine.report import render_json, summary_counts
        findings = [
            _finding("Node.js", "18", date(2025, 4, 30)),
            _finding("Mystery", "1", None, known=False),
        ]
        data = render_json("demo", findings, ["skipped item"], AS_OF,
                           summary_counts(findings, AS_OF))
        self.assertEqual(data["tool"], "repo-time-machine")
        self.assertEqual(data["version"], "0.7.0")
        self.assertEqual(data["summary"]["expired"], 1)
        self.assertEqual(data["summary"]["unknown"], 1)
        self.assertEqual(data["summary"]["total"], 2)
        self.assertEqual(data["migration_order"], ["Node.js 18"])
        self.assertEqual(data["skipped"], ["skipped item"])
        node = data["findings"][0]
        self.assertEqual(node["name"], "Node.js 18")
        self.assertEqual(node["eol"], "2025-04-30")
        self.assertEqual(node["days_left"], -584)  # 2025-04-30 to 2026-12-05
        self.assertEqual(node["risk"], "expired")
        unknown = data["findings"][1]
        self.assertIsNone(unknown["eol"])
        self.assertIsNone(unknown["days_left"])
        self.assertEqual(unknown["risk"], "unknown")

    def test_cli_json_flag_writes_valid_json(self):
        import io
        import json
        from contextlib import redirect_stdout
        from repo_time_machine.cli import main
        root = self._repo({
            "package.json": '{"engines": {"node": ">=18"}, "dependencies": {}}',
            ".ruby-version": "3.1.0\n",
        })
        out = Path(tempfile.mkdtemp()) / "report.json"
        self.addCleanup(lambda: __import__("shutil").rmtree(out.parent, ignore_errors=True))
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(root), "--offline", "--as-of", "2026-12-05",
                                   "--json", str(out)]), 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["summary"]["expired"], 2)  # Node 18 + Ruby 3.1
        names = [f["name"] for f in data["findings"]]
        self.assertIn("Node.js 18", names)
        self.assertIn("Ruby 3.1.0", names)
        self.assertNotIn("durlingmedrano534@gmail.com", out.read_text())

    def test_cli_json_is_after_fix_when_fix_applied(self):
        import io
        import json
        from contextlib import redirect_stdout
        from repo_time_machine.cli import main
        root = self._repo({
            ".github/workflows/ci.yml": ("jobs:\n  test:\n    runs-on: ubuntu-latest\n"
                                         "    steps:\n      - uses: actions/checkout@v3\n"),
        })
        out = Path(tempfile.mkdtemp()) / "report.json"
        self.addCleanup(lambda: __import__("shutil").rmtree(out.parent, ignore_errors=True))
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(root), "--offline", "--as-of", "2026-12-05",
                                   "--fix", "--json", str(out)]), 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["summary"]["expired"], 0)


class TestCIWorkflow(unittest.TestCase):
    """v4: the repo tests itself on every push."""

    def test_workflow_exists_and_runs_the_suite(self):
        import re
        repo_root = Path(__file__).resolve().parent.parent
        workflow = repo_root / ".github" / "workflows" / "tests.yml"
        self.assertTrue(workflow.exists(), "missing .github/workflows/tests.yml")
        text = workflow.read_text(encoding="utf-8")
        self.assertIn("python3 -m unittest discover -s tests", text)
        self.assertIn("actions/checkout@v7", text)
        self.assertIn("actions/setup-python@v7", text)
        self.assertIn("3.11", text)
        self.assertIn("3.13", text)
        # The workflow itself must not pin anything this tool flags
        # as expired: no v3/v4 actions, no ubuntu-22.04 runner.
        self.assertNotRegex(text, r"actions/checkout@v[34]\b")
        self.assertNotIn("ubuntu-22.04", text)



class TestMegaAudit(unittest.TestCase):
    """v5: the mega audit answers 'breaks in X days' and 'breaks at Y users'."""

    def _old_stack(self):
        # Node 18 (EOL 2025-04-30), Python 3.9 (EOL 2025-10-31),
        # Ruby 3.1 (EOL 2025-03-26), checkout v3 (retired 2024-11-12),
        # plus one dependency with no EOL date at all.
        return [
            _finding("Node.js", "18", date(2025, 4, 30)),
            _finding("Python", "3.9", date(2025, 10, 31)),
            _finding("Ruby", "3.1.0", date(2025, 3, 26)),
            Finding("action", "actions/checkout", "v3", "ci.yml",
                    date(2024, 11, 12), True, "", ""),
            Finding("dependency", "left-pad", "^1.0.0", "package.json",
                    None, False, "no EOL tracked", ""),
        ]

    def _audit(self, **overrides):
        from repo_time_machine.mega import MegaParams, run_mega_audit
        params = MegaParams(**overrides)
        return run_mega_audit(self._old_stack(), date(2026, 12, 7), params, "test-repo")

    def test_deterministic_same_seed(self):
        import json
        first = json.dumps(self._audit(), sort_keys=True)
        second = json.dumps(self._audit(), sort_keys=True)
        self.assertEqual(first, second)

    def test_different_seed_changes_simulation(self):
        first = self._audit(seed=42)
        second = self._audit(seed=7)
        probs_a = [y["failure_probability"] for p in first["personas"] for y in p["years"]]
        probs_b = [y["failure_probability"] for p in second["personas"] for y in p["years"]]
        self.assertNotEqual(probs_a, probs_b)
        # ...but the break thresholds (real dates + formulas) do not move.
        self.assertEqual(first["break_table"], second["break_table"])
        self.assertEqual(first["first_break"], second["first_break"])

    def test_horizons_cover_1_2_3_5_years(self):
        audit = self._audit()
        self.assertEqual([t["year"] for t in audit["timeline"]], [1, 2, 3, 5])
        self.assertEqual(audit["timeline"][0]["date"], "2027-12-07")
        self.assertEqual(audit["timeline"][-1]["date"], "2031-12-07")

    def test_break_table_answers_time_and_users(self):
        audit = self._audit()
        rows = {r["item"]: r for r in audit["break_table"]}
        # Node 18 expired 2025-04-30, as_of 2026-12-07 -> already broken.
        node = rows["Node.js 18"]
        self.assertEqual(node["time_break_days"], -586)
        self.assertEqual(node["time_break"], "already broken")
        self.assertEqual(node["first_break"], "time")
        # Load break formula: users0 * (capacity / rps0) = 10000 * (1000/50).
        self.assertEqual(node["load_break_users"], 200000)
        self.assertEqual(node["load_break_rps"], 1000)
        # checkout v3 is an Action: load break from CI capacity,
        # users0 * (200/20) = 100000 users.
        checkout = rows["actions/checkout v3"]
        self.assertEqual(checkout["load_break_users"], 100000)
        self.assertEqual(checkout["time_break_days"], -755)

    def test_first_break_is_the_earliest(self):
        audit = self._audit()
        fb = audit["first_break"]
        self.assertEqual(fb["item"], "actions/checkout v3")
        self.assertEqual(fb["dimension"], "time")
        self.assertEqual(fb["date"], "2024-11-12")
        self.assertEqual(fb["days_from_now"], -755)
        # At the EOL date the user count is still the starting one
        # (the break is already in the past).
        self.assertEqual(fb["users"], 10000)

    def test_unknown_is_never_projected(self):
        audit = self._audit()
        self.assertEqual(len(audit["cannot_project"]), 1)
        self.assertEqual(audit["cannot_project"][0]["item"], "left-pad ^1.0.0")
        items = [r["item"] for r in audit["break_table"]]
        self.assertNotIn("left-pad ^1.0.0", items)

    def test_four_personas_shares_sum_to_one(self):
        from repo_time_machine.mega import PERSONAS
        audit = self._audit()
        self.assertEqual(len(audit["personas"]), 4)
        self.assertAlmostEqual(sum(p["share_of_traffic"] for p in audit["personas"]), 1.0)
        self.assertEqual([p["id"] for p in audit["personas"]],
                         [p["id"] for p in PERSONAS])
        for persona in audit["personas"]:
            self.assertEqual(len(persona["years"]), 4)  # horizons 1,2,3,5
            for year in persona["years"]:
                self.assertGreaterEqual(year["failed_requests_per_day"], 0)

    def test_saturation_uses_the_documented_formula(self):
        import math
        audit = self._audit()
        # rps 50 -> 1000 at +35%/yr: ln(20)/ln(1.35) years.
        expected_years = round(math.log(1000 / 50) / math.log(1.35), 2)
        self.assertEqual(audit["saturation"]["rps_capacity"]["years_from_now"], expected_years)
        self.assertEqual(audit["saturation"]["rps_capacity"]["users_at_saturation"], 200000)

    def test_flat_growth_means_no_load_break(self):
        audit = self._audit(growth=0.0)
        for row in audit["break_table"]:
            self.assertIsNone(row["load_break_date"])
            self.assertIn("never at current growth", row["load_break"])
        self.assertIsNone(audit["saturation"]["rps_capacity"]["years_from_now"])

    def test_late_migration_costs_more_than_on_time(self):
        audit = self._audit()
        on_time = audit["costs"]["on_time"]["hours"]
        self.assertGreater(on_time, 0)
        for late in audit["costs"]["late_by_year"]:
            self.assertGreater(late["total_hours"], on_time)
            self.assertGreater(late["vs_on_time"], 1.0)
        # Costs grow with time: waiting 5 years costs more than 1 year.
        late = audit["costs"]["late_by_year"]
        self.assertGreater(late[-1]["total_hours"], late[0]["total_hours"])

    def test_security_windows_grow_with_time(self):
        audit = self._audit()
        self.assertEqual(len(audit["security_windows"]), 4)  # Node, Python, Ruby, checkout
        for window in audit["security_windows"]:
            days = [w["unpatched_days"] for w in window["windows"]]
            self.assertEqual(days, sorted(days))
            self.assertEqual(window["windows"][-1]["severity"], "critical")

    def test_json_structure_is_complete(self):
        audit = self._audit()
        for key in ("tool", "version", "audit", "target", "as_of", "horizon_years",
                    "seed", "parameters", "timeline", "break_table", "first_break",
                    "cannot_project", "saturation", "security_windows", "personas",
                    "costs", "migration_plan", "assumptions"):
            self.assertIn(key, audit)
        self.assertEqual(audit["audit"], "mega-audit")
        self.assertEqual(audit["version"], "0.7.0")
        # Migration plan is ordered by first break.
        firsts = [s["first_break_date"] for s in audit["migration_plan"]]
        self.assertEqual(firsts, sorted(firsts))
        # Assumptions say what is real and what is a model.
        joined = " ".join(audit["assumptions"])
        self.assertIn("REAL DATA", joined)
        self.assertIn("MODEL", joined)
        self.assertIn("PROJECTION", joined)

    def test_cli_mega_audit_end_to_end(self):
        import io
        import json
        from contextlib import redirect_stdout
        from repo_time_machine.cli import main
        root = Path(tempfile.mkdtemp())
        (root / "package.json").write_text(
            '{"engines": {"node": ">=18"}, "dependencies": {}}', encoding="utf-8")
        (root / ".python-version").write_text("3.9\n", encoding="utf-8")
        out_md = Path(tempfile.mkdtemp()) / "mega.md"
        out_json = Path(tempfile.mkdtemp()) / "mega.json"
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(root), "--offline", "--as-of", "2026-12-07",
                                   "--mega-audit", "--mega-md", str(out_md),
                                   "--mega-json", str(out_json)]), 0)
        console = buf.getvalue()
        self.assertIn("MEGA AUDIT", console)
        self.assertIn("breaks FIRST", console)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertEqual(data["audit"], "mega-audit")
        self.assertEqual(data["first_break"]["item"], "Node.js 18")
        self.assertEqual(data["first_break"]["dimension"], "time")
        md = out_md.read_text(encoding="utf-8")
        self.assertIn("First break point", md)
        self.assertIn("Break thresholds", md)
        self.assertIn("Assumptions", md)


class TestOSV(unittest.TestCase):
    """v6: OSV.dev parsing — all with canned responses, never the network."""

    def _lodash_vuln(self):
        return {
            "id": "GHSA-p6mc-m468-83gw",
            "aliases": ["CVE-2020-8203"],
            "summary": "Prototype Pollution in lodash",
            "database_specific": {"severity": "HIGH"},
            "severity": [{"type": "CVSS_V3",
                          "score": "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:N/I:H/A:H"}],
            "affected": [{
                "package": {"name": "lodash", "ecosystem": "npm"},
                "ranges": [{"type": "SEMVER", "events": [
                    {"introduced": "0"}, {"fixed": "4.17.21"}]}],
            }],
        }

    def test_cvss_v3_score_matches_known_value(self):
        from repo_time_machine.osv import _cvss_v3_score
        # CVE-2020-8203 (lodash): published CVSS 3.1 base score 7.4.
        self.assertEqual(
            _cvss_v3_score("CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:N/I:H/A:H"), 7.4)
        self.assertIsNone(_cvss_v3_score("not-a-vector"))
        self.assertIsNone(_cvss_v3_score("CVSS:3.1/AV:X/AC:L/PR:N/UI:N/S:U/C:N/I:H/A:H"))

    def test_range_affects_and_fixed_version(self):
        from repo_time_machine.osv import _range_affects
        entry = self._lodash_vuln()["affected"][0]
        self.assertEqual(_range_affects("4.17.20", entry), (True, "4.17.21"))
        self.assertEqual(_range_affects("4.17.21", entry), (False, None))
        self.assertEqual(_range_affects("4.17.19", entry), (True, "4.17.21"))

    def test_parse_vuln_prefers_cve_and_fixed(self):
        from repo_time_machine.osv import _parse_vuln
        record = _parse_vuln(self._lodash_vuln(), "4.17.20")
        self.assertIsNotNone(record)
        self.assertEqual(record["id"], "CVE-2020-8203")
        self.assertEqual(record["severity"], "high")
        self.assertEqual(record["fixed_version"], "4.17.21")
        self.assertIsNone(_parse_vuln(self._lodash_vuln(), "4.17.21"))

    def test_parse_vuln_without_ranges_is_affected(self):
        """querybatch omits `affected` — a returned vuln affects the
        queried version; the fix version is resolved separately."""
        from repo_time_machine.osv import _parse_vuln
        vuln = {"id": "GHSA-qw6h-vgh9-j6wx",
                "summary": "Express.js XSS",
                "severity": [{"type": "CVSS_V3",
                              "score": "CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:L/A:L"}]}
        record = _parse_vuln(vuln, "4.17.1")
        self.assertIsNotNone(record)
        self.assertEqual(record["id"], "GHSA-qw6h-vgh9-j6wx")
        self.assertIsNone(record["fixed_version"])

    def test_dedupe_and_commit_hash_fix(self):
        from repo_time_machine.osv import _dedupe_vulns, _parse_vuln
        vulns = [
            {"id": "CVE-2023-43804", "osv_id": "GHSA-a", "severity": "unknown",
             "cvss_score": None, "cvss_vector": None, "summary": "",
             "fixed_version": "01220354d389cd05474713f8c982d05c9b17aafb"},
            {"id": "CVE-2023-43804", "osv_id": "PYSEC-b", "severity": "high",
             "cvss_score": 7.5, "cvss_vector": None, "summary": "",
             "fixed_version": "1.26.17"},
        ]
        deduped = _dedupe_vulns(vulns)
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]["fixed_version"], "1.26.17")
        self.assertEqual(deduped[0]["severity"], "high")
        # A commit hash is never reported as the fix version.
        vuln = {"id": "GHSA-c", "affected": [{
            "package": {"name": "urllib3", "ecosystem": "PyPI"},
            "ranges": [{"type": "ECOSYSTEM", "events": [
                {"introduced": "0"},
                {"fixed": "01220354d389cd05474713f8c982d05c9b17aafb"}]}]}]}
        record = _parse_vuln(vuln, "1.26.5", name="urllib3", ecosystem="PyPI")
        self.assertIsNotNone(record)
        self.assertIsNone(record["fixed_version"])

    def test_query_osv_batch_with_injected_post(self):
        from repo_time_machine.osv import query_osv, summarize_osv
        calls = []

        def fake_post(url, payload, timeout):
            import json as _json
            if "/v1/vulns/" in url:
                return self._lodash_vuln()
            calls.append(_json.loads(payload.decode("utf-8")))
            return {"results": [
                {"vulns": [self._lodash_vuln()]},
                {},
            ]}

        results = query_osv(
            [{"ecosystem": "npm", "name": "lodash", "version": "4.17.20"},
             {"ecosystem": "npm", "name": "express", "version": "4.18.2"}],
            cache_path=None, post=fake_post)
        self.assertEqual(len(calls), 1)  # one batched request, not one per package
        self.assertEqual(calls[0]["queries"][0]["package"]["name"], "lodash")
        lodash = results[("npm", "lodash", "4.17.20")]
        self.assertEqual(lodash["status"], "ok")
        self.assertEqual(len(lodash["vulns"]), 1)
        self.assertEqual(lodash["counts"], {"high": 1})
        self.assertEqual(results[("npm", "express", "4.18.2")]["vulns"], [])
        totals = summarize_osv(results)
        self.assertEqual(totals["packages_checked"], 2)
        self.assertEqual(totals["packages_vulnerable"], 1)
        self.assertEqual(totals["vulns_total"], 1)
        self.assertEqual(totals["high"], 1)

    def test_query_osv_batch_failure_falls_back_to_single_queries(self):
        from repo_time_machine.osv import query_osv

        def flaky_post(url, payload, timeout):
            import json as _json
            if "querybatch" in url:
                raise ConnectionError("batch endpoint down")
            return {"vulns": [self._lodash_vuln()]}

        results = query_osv(
            [{"ecosystem": "npm", "name": "lodash", "version": "4.17.20"}],
            cache_path=None, post=flaky_post)
        lodash = results[("npm", "lodash", "4.17.20")]
        self.assertEqual(lodash["status"], "ok")
        self.assertEqual(len(lodash["vulns"]), 1)
        self.assertEqual(lodash["vulns"][0]["id"], "CVE-2020-8203")

    def test_query_osv_offline_and_failure_never_raise(self):
        from repo_time_machine.osv import query_osv
        offline = query_osv(
            [{"ecosystem": "npm", "name": "lodash", "version": "4.17.20"}],
            offline=True, cache_path=None)
        self.assertEqual(offline[("npm", "lodash", "4.17.20")]["status"], "unavailable")

        def boom(url, payload, timeout):
            raise ConnectionError("no network")

        failed = query_osv(
            [{"ecosystem": "npm", "name": "lodash", "version": "4.17.20"}],
            cache_path=None, post=boom)
        self.assertEqual(failed[("npm", "lodash", "4.17.20")]["status"], "unavailable")

    def test_query_osv_cache_survives_network_failure(self):
        from repo_time_machine.osv import query_osv
        cache_file = Path(tempfile.mkdtemp()) / "osv.json"
        good_calls = []

        def good_post(url, payload, timeout):
            good_calls.append(1)
            return {"results": [{"vulns": [self._lodash_vuln()]}]}

        first = query_osv(
            [{"ecosystem": "npm", "name": "lodash", "version": "4.17.20"}],
            cache_path=cache_file, post=good_post)
        self.assertEqual(first[("npm", "lodash", "4.17.20")]["status"], "ok")

        def boom(url, payload, timeout):
            raise ConnectionError("no network")

        second = query_osv(
            [{"ecosystem": "npm", "name": "lodash", "version": "4.17.20"}],
            cache_path=cache_file, post=boom)
        self.assertEqual(second[("npm", "lodash", "4.17.20")]["status"], "ok")
        self.assertEqual(len(second[("npm", "lodash", "4.17.20")]["vulns"]), 1)


class TestLockfiles(unittest.TestCase):
    def _root(self, files):
        root = Path(tempfile.mkdtemp())
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return root

    def test_package_lock_resolves_exact_versions(self):
        root = self._root({
            "package.json": '{"dependencies": {"lodash": "^4.17.20", "express": "^4.18.2"}}',
            "package-lock.json": '{"lockfileVersion": 3, "packages": {'
                                 '"": {"name": "demo"}, '
                                 '"node_modules/lodash": {"version": "4.17.20"}, '
                                 '"node_modules/express": {"version": "4.18.2"}, '
                                 '"node_modules/accepts": {"version": "1.3.8"}}}',
        })
        findings, _ = detect(root)
        by_name = {f.name: f for f in findings if f.kind == "dependency"}
        self.assertEqual(by_name["lodash"].exact_version, "4.17.20")
        self.assertEqual(by_name["lodash"].current, "4.17.20")
        self.assertEqual(by_name["lodash"].ecosystem, "npm")
        # Transitive-only dep from the lockfile is listed, not hidden.
        self.assertEqual(by_name["accepts"].exact_version, "1.3.8")
        self.assertIn("transitive", by_name["accepts"].extra)

    def test_poetry_and_pipfile_locks(self):
        root = self._root({
            "Pipfile.lock": '{"default": {"urllib3": {"version": "==1.26.5"}}, "develop": {}}',
            "poetry.lock": '[[package]]\nname = "requests"\nversion = "2.31.0"\n',
        })
        findings, _ = detect(root)
        by_name = {f.name: f for f in findings if f.kind == "dependency"}
        self.assertEqual(by_name["urllib3"].exact_version, "1.26.5")
        self.assertEqual(by_name["requests"].exact_version, "2.31.0")
        self.assertEqual(by_name["requests"].ecosystem, "PyPI")

    def test_gemfile_lock_and_go_sum(self):
        root = self._root({
            "Gemfile.lock": "GEM\n  specs:\n    rails (7.0.4)\n    rack (2.2.4)\n\nPLATFORMS\n  ruby\n",
            "go.sum": "github.com/gin-gonic/gin v1.9.1 h1:abc=\n"
                      "github.com/gin-gonic/gin v1.9.1/go.mod h1:def=\n"
                      "golang.org/x/net v0.10.0 h1:ghi=\n"
                      "golang.org/x/net v0.10.0/go.mod h1:jkl=\n",
        })
        findings, _ = detect(root)
        by_name = {f.name: f for f in findings if f.kind == "dependency"}
        self.assertEqual(by_name["rails"].exact_version, "7.0.4")
        self.assertEqual(by_name["github.com/gin-gonic/gin"].exact_version, "v1.9.1")
        self.assertEqual(by_name["golang.org/x/net"].exact_version, "v0.10.0")

    def test_unpinned_range_is_not_treated_as_exact(self):
        root = self._root({
            "package.json": '{"dependencies": {"lodash": "^4.17.20"}}',
        })
        findings, _ = detect(root)
        dep = [f for f in findings if f.kind == "dependency" and f.name == "lodash"][0]
        self.assertEqual(dep.exact_version, "")
        self.assertEqual(dep.ecosystem, "npm")


class TestNewEolTables(unittest.TestCase):
    def test_java_dotnet_postgres_mysql_redis_nginx(self):
        cases = [
            ("java", "17", date(2026, 9, 30)),
            ("java", "21", date(2028, 9, 30)),
            ("dotnet", "8", date(2026, 11, 10)),
            ("dotnet", "10", date(2028, 11, 14)),
            ("postgres", "16", date(2028, 11, 9)),
            ("postgres", "14", date(2026, 11, 12)),
            ("mysql", "8.0", date(2026, 4, 30)),
            ("mysql", "8.4", date(2032, 4, 30)),
            ("redis", "7.2", date(2029, 12, 1)),
            ("redis", "8.0", date(2026, 12, 1)),
            ("nginx", "1.26", date(2025, 4, 23)),
            ("nginx", "1.28", date(2026, 4, 14)),
        ]
        for product, cycle, expected in cases:
            eol, _note, known = lookup(product, cycle)
            self.assertTrue(known, f"{product} {cycle}")
            self.assertEqual(eol, expected, f"{product} {cycle}")

    def test_nginx_mainline_is_not_guessed(self):
        eol, _note, known = lookup("nginx", "1.27")
        self.assertFalse(known)
        self.assertIsNone(eol)

    def test_docker_images_and_compose_and_pom(self):
        root = Path(tempfile.mkdtemp())
        (root / "Dockerfile").write_text(
            "FROM postgres:16\nFROM eclipse-temurin:17-jre\n"
            "FROM mcr.microsoft.com/dotnet/aspnet:8.0\n", encoding="utf-8")
        (root / "docker-compose.yml").write_text(
            "services:\n  db:\n    image: redis:7.2-alpine\n  web:\n    image: nginx:1.26-alpine\n",
            encoding="utf-8")
        (root / "pom.xml").write_text(
            "<project><properties><java.version>17</java.version></properties></project>",
            encoding="utf-8")
        findings, _ = detect(root)
        by_image = {f.name: f for f in findings if f.kind == "base-image"}
        by_service = {f.name: f for f in findings if f.kind == "service"}
        by_runtime = {f.name: f for f in findings if f.kind == "runtime"}
        self.assertEqual(by_image["postgres:16"].eol, date(2028, 11, 9))
        self.assertEqual(by_image["eclipse-temurin:17-jre"].eol, date(2026, 9, 30))
        self.assertEqual(by_image["mcr.microsoft.com/dotnet/aspnet:8.0"].eol, date(2026, 11, 10))
        self.assertEqual(by_service["service db (redis:7.2-alpine)"].eol, date(2029, 12, 1))
        self.assertEqual(by_service["service web (nginx:1.26-alpine)"].eol, date(2025, 4, 23))
        self.assertEqual(by_runtime["Java"].eol, date(2026, 9, 30))


class TestMegaAuditWithCves(unittest.TestCase):
    def _audit(self, vulns):
        from repo_time_machine.mega import MegaParams, run_mega_audit
        findings = [
            Finding("runtime", "Node.js", "18", "package.json",
                    date(2025, 4, 30), True, "", "Upgrade to Node 24."),
            Finding("dependency", "lodash", "4.17.20", "package-lock.json",
                    None, False, "", "", "locked", "npm", "4.17.20",
                    vulns=vulns, vuln_status="ok"),
        ]
        return run_mega_audit(findings, date(2026, 12, 7), MegaParams(), "demo")

    def test_cves_raise_failure_probability(self):
        clean = self._audit([])
        with_cves = self._audit([
            {"id": "CVE-2020-8203", "osv_id": "GHSA-x", "severity": "critical",
             "cvss_score": 9.8, "cvss_vector": None, "summary": "x",
             "fixed_version": "4.17.21"},
            {"id": "CVE-2021-1234", "osv_id": "GHSA-y", "severity": "high",
             "cvss_score": 7.5, "cvss_vector": None, "summary": "y",
             "fixed_version": "4.17.21"},
        ])
        self.assertEqual(with_cves["vulnerabilities"]["total"], 2)
        self.assertEqual(with_cves["vulnerabilities"]["critical"], 1)
        self.assertGreater(
            with_cves["timeline"][0]["failure_probability_per_request"],
            clean["timeline"][0]["failure_probability_per_request"])
        self.assertEqual(with_cves["timeline"][0]["open_cves"], 2)
        self.assertEqual(with_cves["timeline"][0]["critical_cves"], 1)

    def test_unrated_cves_still_weigh_and_vulns_total_key(self):
        # summarize_osv() calls the count "vulns_total" — the audit
        # must accept that spelling, and unrated CVEs must weigh.
        from repo_time_machine.mega import MegaParams, run_mega_audit
        findings = [
            Finding("runtime", "Node.js", "18", "package.json",
                    date(2025, 4, 30), True, "", "Upgrade to Node 24."),
        ]
        totals = {"vulns_total": 3, "critical": 0, "high": 0, "medium": 0,
                  "low": 0, "unknown": 3, "packages_checked": 3,
                  "packages_vulnerable": 1}
        audit = run_mega_audit(findings, date(2026, 12, 7), MegaParams(),
                               "demo", vuln_totals=totals)
        self.assertEqual(audit["vulnerabilities"]["total"], 3)
        self.assertEqual(audit["timeline"][0]["open_cves"], 3)
        self.assertGreater(audit["timeline"][0]["failure_probability_per_request"], 0.001)

    def test_break_table_carries_cve_info(self):
        audit = self._audit([
            {"id": "CVE-2020-8203", "osv_id": "GHSA-x", "severity": "critical",
             "cvss_score": 9.8, "cvss_vector": None, "summary": "x",
             "fixed_version": "4.17.21"},
        ])
        node_row = [r for r in audit["break_table"] if "Node.js" in r["item"]][0]
        self.assertIn("cves", node_row)
        # The CVE belongs to lodash, not Node — Node's own row stays clean.
        self.assertEqual(node_row["cves"]["total"], 0)
        self.assertIn("vulnerabilities", audit)


class TestCliOsvOffline(unittest.TestCase):
    def test_offline_scan_never_touches_network(self):
        import io
        from contextlib import redirect_stdout
        from repo_time_machine.cli import main
        root = Path(tempfile.mkdtemp())
        (root / "package.json").write_text(
            '{"dependencies": {"lodash": "4.17.20"}}', encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(root), "--offline", "--as-of", "2026-12-07"]), 0)
        self.assertIn("OSV check skipped (--offline)", buf.getvalue())


class TestApisV7(unittest.TestCase):
    """v7: external APIs, services and frameworks."""

    def _repo(self, files):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        for rel, content in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.addCleanup(tmp.cleanup)
        return root

    def _by_kind(self, findings, kind):
        # Keyed by display name ("OpenAI model gpt-3.5-turbo-0301"):
        # several api findings share a name and differ by version.
        return {f"{f.name} {f.current}" if f.current not in f.name else f.name: f
                for f in findings if f.kind == kind}

    def test_openai_models_dated(self):
        root = self._repo({"app.py": (
            'from openai import OpenAI\n'
            'client = OpenAI()\n'
            'client.chat.completions.create(model="gpt-3.5-turbo-0301")\n'
            'client.chat.completions.create(model="gpt-4o")\n'
            'client.chat.completions.create(model="gpt-5-2025-08-07")\n')})
        findings, _ = detect(root)
        apis = self._by_kind(findings, "api")
        self.assertEqual(apis["OpenAI model gpt-3.5-turbo-0301"].eol, date(2024, 9, 13))
        self.assertEqual(apis["OpenAI model gpt-5-2025-08-07"].eol, date(2026, 12, 11))
        current = apis["OpenAI model gpt-4o"]
        self.assertIsNone(current.eol)
        self.assertFalse(current.eol_known)

    def test_anthropic_and_gemini_models(self):
        root = self._repo({"chat.py": (
            'import anthropic\n'
            'client.messages.create(model="claude-2.0", max_tokens=10, messages=[])\n'
            'client.messages.create(model="claude-instant-1.2", max_tokens=10, messages=[])\n'),
            "gen.js": 'const m = "gemini-1.5-flash";\n'})
        findings, _ = detect(root)
        apis = self._by_kind(findings, "api")
        self.assertEqual(apis["Anthropic model claude-2.0"].eol, date(2025, 7, 21))
        self.assertEqual(apis["Anthropic model claude-instant-1.2"].eol, date(2024, 11, 6))
        self.assertEqual(apis["Google Gemini model gemini-1.5-flash"].eol, date(2025, 9, 29))

    def test_env_file_model(self):
        root = self._repo({".env": "OPENAI_MODEL=gpt-3.5-turbo-0301\n"})
        findings, _ = detect(root)
        apis = [f for f in findings if f.kind == "api"]
        self.assertEqual(len(apis), 1)
        self.assertEqual(apis[0].eol, date(2024, 9, 13))

    def test_version_headers(self):
        root = self._repo({"pay.js": (
            'fetch("https://api.stripe.com/v1/charges", {headers: '
            '{"Stripe-Version": "2024-06-20"}});\n'
            'fetch("https://api.github.com/repos/a/b", {headers: '
            '{"X-GitHub-Api-Version": "2022-11-28"}});\n')})
        findings, _ = detect(root)
        apis = self._by_kind(findings, "api")
        stripe = apis["Stripe API 2024-06-20"]
        self.assertIsNone(stripe.eol)
        self.assertFalse(stripe.eol_known)
        self.assertIn("no removal date", stripe.note.lower())
        github = apis["GitHub API 2022-11-28"]
        self.assertEqual(github.eol, date(2028, 3, 10))
        root2 = self._repo({"gh.py": 'H = {"X-GitHub-Api-Version": "2026-03-10"}\n'})
        findings2, _ = detect(root2)
        current = self._by_kind(findings2, "api")["GitHub API 2026-03-10"]
        self.assertIsNone(current.eol)
        self.assertTrue(current.eol_known)

    def test_no_api_scan_marker_opts_out(self):
        # A data file that lists model ids (like the tool's own tables)
        # can opt out; the file is listed as skipped, not flagged.
        root = self._repo({"models.py": (
            "# repo-time-machine: no-api-scan\n"
            'RETIRED = {"gpt-3.5-turbo-0301": "2024-09-13"}\n')})
        findings, skipped = detect(root)
        self.assertEqual([f for f in findings if f.kind == "api"], [])
        self.assertTrue(any("opted out" in s for s in skipped))

    def test_gpt_call_is_not_a_model(self):
        # Regression: "gpt_call" is a function/tool name in real code
        # (found in babyagi), not a model id. It must not be flagged.
        root = self._repo({"tools.py": (
            'def gpt_call(prompt):\n'
            '    return client.chat.completions.create(model="gpt_call")\n'
            'TOOL = "gpt_client"\n')})
        findings, _ = detect(root)
        self.assertEqual([f for f in findings if f.kind == "api"], [])

    def test_tests_dir_not_scanned_for_apis(self):
        root = self._repo({"tests/test_api.py": 'model="gpt-3.5-turbo-0301"\n',
                           "app.py": 'x = 1\n'})
        findings, _ = detect(root)
        self.assertEqual([f for f in findings if f.kind == "api"], [])

    def test_compose_services_by_name(self):
        root = self._repo({"docker-compose.yml": (
            "services:\n"
            "  db:\n"
            "    image: postgres:14\n"
            "  cache:\n"
            "    image: redis:latest\n"
            "  web:\n"
            "    build: .\n"
            "  worker:\n"
            "    image: ${WORKER_IMAGE}\n")})
        findings, skipped = detect(root)
        services = self._by_kind(findings, "service")
        self.assertEqual(services["service db (postgres:14)"].eol, date(2026, 11, 12))
        latest = services["service cache (redis:latest)"]
        self.assertIsNone(latest.eol)
        self.assertIn("unpinned", latest.note.lower())
        built = services["service web (build)"]
        self.assertIsNone(built.eol)
        self.assertIn("builds from source", built.note)
        self.assertNotIn("service worker", services)
        self.assertTrue(any("variable" in s for s in skipped))

    def test_compose_suffixed_filename(self):
        root = self._repo({"docker-compose.local.yml": (
            "services:\n  db:\n    image: mysql:8.0\n")})
        findings, _ = detect(root)
        services = self._by_kind(findings, "service")
        self.assertEqual(services["service db (mysql:8.0)"].eol, date(2026, 4, 30))

    def test_frameworks_django_laravel_rails_angular(self):
        root = self._repo({
            "requirements.txt": "Django==4.2.5\n",
            "composer.json": '{"require": {"php": ">=8.1", "laravel/framework": "^11.0"}}',
            "Gemfile": 'gem "rails", "~> 7.1.0"\n',
            "package.json": '{"dependencies": {"@angular/core": "^17.3.0"}}',
        })
        findings, _ = detect(root)
        frameworks = self._by_kind(findings, "framework")
        self.assertEqual(frameworks["Django 4.2"].eol, date(2026, 4, 7))
        self.assertEqual(frameworks["Laravel 11"].eol, date(2026, 3, 12))
        self.assertEqual(frameworks["Rails 7.1"].eol, date(2025, 10, 1))
        self.assertEqual(frameworks["Angular 17"].eol, date(2025, 5, 15))
        runtimes = self._by_kind(findings, "runtime")
        self.assertEqual(runtimes["PHP 8.1"].eol, date(2025, 12, 31))

    def test_new_eol_tables(self):
        cases = [
            ("django", "4.2", date(2026, 4, 7)),
            ("django", "5.2", date(2028, 4, 30)),
            ("laravel", "11", date(2026, 3, 12)),
            ("laravel", "13", date(2028, 3, 17)),
            ("rails", "7.1", date(2025, 10, 1)),
            ("rails", "8.1", date(2027, 10, 10)),
            ("angular", "17", date(2025, 5, 15)),
            ("angular", "22", date(2028, 6, 30)),
            ("php", "8.1", date(2025, 12, 31)),
            ("php", "8.5", date(2029, 12, 31)),
        ]
        for product, cycle, expected in cases:
            eol, _note, known = lookup(product, cycle)
            self.assertTrue(known, f"{product} {cycle}")
            self.assertEqual(eol, expected, f"{product} {cycle}")

    def test_mega_audit_includes_api_break(self):
        root = self._repo({"app.py": 'model="gpt-3.5-turbo-0301"\n'})
        findings, _ = detect(root)
        audit = run_mega_audit(findings, date(2026, 12, 7), MegaParams(), "demo")
        rows = [r for r in audit["break_table"] if r["kind"] == "api"]
        self.assertEqual(len(rows), 1)
        self.assertLess(rows[0]["time_break_days"], 0)
        self.assertIsNone(rows[0]["load_break_users"])
        self.assertEqual(audit["first_break"]["kind"], "api")
        self.assertIn("gpt-3.5-turbo-0301", audit["first_break"]["item"])

    def test_security_flags_api_and_unpinned(self):
        root = self._repo({
            "app.py": 'model="gpt-3.5-turbo-0301"\n',
            "docker-compose.yml": "services:\n  cache:\n    image: redis:latest\n",
        })
        findings, _ = detect(root)
        flags = security_flags(root, findings, date(2026, 12, 7))
        by_title = {f["title"]: f for f in flags}
        api_flag = [f for f in flags if "gpt-3.5-turbo-0301" in f["title"]]
        self.assertEqual(len(api_flag), 1)
        self.assertEqual(api_flag[0]["severity"], "critical")
        unpinned = [f for f in flags if "unpinned image" in f["title"]]
        self.assertEqual(len(unpinned), 1)
        self.assertEqual(unpinned[0]["severity"], "medium")

    def test_fix_never_touches_apis(self):
        root = self._repo({"app.py": 'model="gpt-3.5-turbo-0301"\n'})
        findings, _ = detect(root)
        self.assertEqual(plan_fixes(root, findings, date(2026, 12, 7)), [])


if __name__ == "__main__":
    unittest.main()
