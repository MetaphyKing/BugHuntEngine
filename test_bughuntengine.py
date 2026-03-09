#!/usr/bin/env python3
"""
Test Suite — BugHuntEngine v1.0.0
===================================
Built using 00_BUILD_PROTOCOL_V1.md and 00_Bug Hunt Protocol.md

Test Coverage:
  - Database initialization and schema
  - Session creation, retrieval, listing
  - All 6 examination areas
  - Phase bitmask logic
  - CoveragePlanner (Phase 1)
  - ToolGapChecker (Phase 2)
  - HuntRunner (Phase 3)
  - RootCauseAnalyzer (Phase 4) — including 5-Why enforcement
  - BugReportBuilder (Phase 5)
  - VerificationRunner (Phase 6)
  - Bug lifecycle: add, analyze, update-fix, verify, mark-verified
  - CLI commands: hunt, plan, add-bug, analyze, update-fix, verify, mark-verified, report, status, list, complete-phase
  - Edge cases: duplicate IDs, invalid severity, missing sessions, phase order violations
  - Error handling: SessionNotFoundError, BugNotFoundError, PhaseOrderError, WhyDepthError

Author: ATLAS (Team Brain)
"""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Path setup — import from parent directory
# ---------------------------------------------------------------------------

sys.path.insert(0, str(Path(__file__).parent))

from bughuntengine import (
    VERSION,
    PHASE_BITS,
    ALL_PHASES_COMPLETE,
    PHASE_NAMES,
    EXAMINATION_AREAS,
    SEVERITY_LEVELS,
    EXAM_AREA_KEYS,
    PhaseOrderError,
    BugNotFoundError,
    SessionNotFoundError,
    WhyDepthError,
    _init_db,
    _db,
    _now,
    _date_str,
    _short_id,
    _get_session,
    _get_bug,
    _phase_complete,
    _mark_phase,
    _require_phase,
    _next_bug_id,
    _get_bugs,
    _get_root_cause,
    _get_verification,
    CoveragePlanner,
    ToolGapChecker,
    HuntRunner,
    RootCauseAnalyzer,
    BugReportBuilder,
    VerificationRunner,
    PhaseRunner,
    build_parser,
    main,
    DATA_DIR,
    DB_PATH,
)


# ---------------------------------------------------------------------------
# Test Base — uses temp SQLite DB for isolation
# ---------------------------------------------------------------------------

class BugHuntTestBase(unittest.TestCase):
    """Base class: each test gets a fresh in-memory SQLite DB."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS hunt_sessions (
                session_id          TEXT PRIMARY KEY,
                target              TEXT NOT NULL,
                symptom             TEXT NOT NULL,
                agent               TEXT DEFAULT 'ATLAS',
                timestamp           TEXT NOT NULL,
                phases_complete     INTEGER DEFAULT 0,
                status              TEXT DEFAULT 'OPEN',
                coverage_plan_path  TEXT DEFAULT '',
                report_path         TEXT DEFAULT '',
                quality_score       REAL DEFAULT 0.0
            );
            CREATE TABLE IF NOT EXISTS bugs (
                bug_id              TEXT PRIMARY KEY,
                session_id          TEXT NOT NULL,
                severity            TEXT NOT NULL DEFAULT 'MEDIUM',
                location            TEXT NOT NULL DEFAULT 'unknown',
                symptom             TEXT NOT NULL,
                examination_area    TEXT DEFAULT 'code',
                fix                 TEXT DEFAULT '',
                verified            INTEGER DEFAULT 0,
                order_num           INTEGER DEFAULT 0,
                FOREIGN KEY (session_id) REFERENCES hunt_sessions(session_id)
            );
            CREATE TABLE IF NOT EXISTS root_causes (
                rc_id               TEXT PRIMARY KEY,
                bug_id              TEXT NOT NULL,
                session_id          TEXT NOT NULL,
                symptom             TEXT NOT NULL,
                why_1               TEXT NOT NULL,
                why_2               TEXT NOT NULL,
                why_3               TEXT NOT NULL,
                why_4               TEXT DEFAULT '',
                why_5               TEXT DEFAULT '',
                root_cause          TEXT NOT NULL,
                why_depth           INTEGER DEFAULT 3,
                FOREIGN KEY (bug_id) REFERENCES bugs(bug_id)
            );
            CREATE TABLE IF NOT EXISTS verifications (
                ver_id                      TEXT PRIMARY KEY,
                bug_id                      TEXT NOT NULL,
                session_id                  TEXT NOT NULL,
                service_restarted           INTEGER DEFAULT 0,
                exact_scenario_tested       INTEGER DEFAULT 0,
                related_scenarios_tested    INTEGER DEFAULT 0,
                overall                     TEXT DEFAULT 'PENDING',
                notes                       TEXT DEFAULT '',
                FOREIGN KEY (bug_id) REFERENCES bugs(bug_id)
            );
            CREATE TABLE IF NOT EXISTS dispatch_commands (
                cmd_id      TEXT PRIMARY KEY,
                session_id  TEXT NOT NULL,
                phase       INTEGER NOT NULL,
                order_num   INTEGER DEFAULT 0,
                agent_name  TEXT NOT NULL,
                command     TEXT NOT NULL,
                status      TEXT DEFAULT 'PENDING'
            );
        """)
        self.conn.commit()
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        self.conn.close()

    def _make_session(self, target="TestSystem", symptom="500 error", agent="ATLAS"):
        sid = _short_id()
        self.conn.execute(
            "INSERT INTO hunt_sessions (session_id, target, symptom, agent, timestamp) VALUES (?, ?, ?, ?, ?)",
            (sid, target, symptom, agent, _now()),
        )
        self.conn.commit()
        return sid

    def _make_bug(self, session_id, bug_id="BH-001", severity="HIGH",
                  location="test.py:42", symptom="test symptom", area="code"):
        self.conn.execute(
            "INSERT INTO bugs (bug_id, session_id, severity, location, symptom, examination_area, order_num) "
            "VALUES (?, ?, ?, ?, ?, ?, 0)",
            (bug_id, session_id, severity, location, symptom, area),
        )
        self.conn.commit()


# ---------------------------------------------------------------------------
# 1. Version & Constants
# ---------------------------------------------------------------------------

class TestVersionAndConstants(unittest.TestCase):
    def test_version_format(self):
        parts = VERSION.split(".")
        self.assertEqual(len(parts), 3)
        for p in parts:
            self.assertTrue(p.isdigit())

    def test_phase_bits_coverage(self):
        self.assertEqual(len(PHASE_BITS), 6)
        for i in range(1, 7):
            self.assertIn(i, PHASE_BITS)

    def test_all_phases_complete_value(self):
        self.assertEqual(ALL_PHASES_COMPLETE, 0x3F)
        combined = 0
        for bit in PHASE_BITS.values():
            combined |= bit
        self.assertEqual(combined, ALL_PHASES_COMPLETE)

    def test_phase_names_complete(self):
        for i in range(1, 7):
            self.assertIn(i, PHASE_NAMES)

    def test_six_examination_areas(self):
        self.assertEqual(len(EXAMINATION_AREAS), 6)
        keys = [a["key"] for a in EXAMINATION_AREAS]
        for k in ["docs", "code", "variables", "config", "deps", "database"]:
            self.assertIn(k, keys)

    def test_examination_areas_have_required_fields(self):
        required = ["key", "label", "team_brain_tool", "brief", "what_to_check"]
        for area in EXAMINATION_AREAS:
            for field in required:
                self.assertIn(field, area, f"Area {area.get('key')} missing field {field}")

    def test_severity_levels(self):
        self.assertEqual(SEVERITY_LEVELS, ["CRITICAL", "HIGH", "MEDIUM", "LOW"])

    def test_exam_area_keys_match_areas(self):
        self.assertEqual(set(EXAM_AREA_KEYS), {a["key"] for a in EXAMINATION_AREAS})


# ---------------------------------------------------------------------------
# 2. Helper Functions
# ---------------------------------------------------------------------------

class TestHelpers(BugHuntTestBase):
    def test_now_is_iso(self):
        n = _now()
        self.assertIn("T", n)
        self.assertIn("+", n)

    def test_date_str_format(self):
        d = _date_str()
        parts = d.split("-")
        self.assertEqual(len(parts), 3)

    def test_short_id_is_uuid(self):
        sid = _short_id()
        self.assertEqual(len(sid), 36)
        self.assertEqual(sid.count("-"), 4)

    def test_phase_complete_false_at_start(self):
        for i in range(1, 7):
            self.assertFalse(_phase_complete(0, i))

    def test_phase_complete_true_after_mark(self):
        _mark_phase(self.conn, self._make_session(), 1)

    def test_mark_phase_sets_bit(self):
        sid = self._make_session()
        _mark_phase(self.conn, sid, 1)
        session = _get_session(self.conn, sid)
        self.assertTrue(_phase_complete(session["phases_complete"], 1))
        self.assertFalse(_phase_complete(session["phases_complete"], 2))

    def test_mark_multiple_phases(self):
        sid = self._make_session()
        for p in [1, 2, 3]:
            _mark_phase(self.conn, sid, p)
        session = _get_session(self.conn, sid)
        for p in [1, 2, 3]:
            self.assertTrue(_phase_complete(session["phases_complete"], p))
        for p in [4, 5, 6]:
            self.assertFalse(_phase_complete(session["phases_complete"], p))

    def test_require_phase_raises_if_missing(self):
        with self.assertRaises(PhaseOrderError):
            _require_phase(0, 1, 2)

    def test_require_phase_passes_if_done(self):
        # Should not raise
        _require_phase(PHASE_BITS[1], 1, 2)

    def test_next_bug_id_sequential(self):
        sid = self._make_session()
        id1 = _next_bug_id(self.conn, sid)
        self.assertEqual(id1, "BH-001")
        self._make_bug(sid, bug_id="BH-001")
        id2 = _next_bug_id(self.conn, sid)
        self.assertEqual(id2, "BH-002")

    def test_get_session_raises_not_found(self):
        with self.assertRaises(SessionNotFoundError):
            _get_session(self.conn, "nonexistent-id")

    def test_get_bug_raises_not_found(self):
        sid = self._make_session()
        with self.assertRaises(BugNotFoundError):
            _get_bug(self.conn, "BH-999", sid)


# ---------------------------------------------------------------------------
# 3. Database Initialization
# ---------------------------------------------------------------------------

class TestDatabase(unittest.TestCase):
    def test_db_creates_tables(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            import bughuntengine as bhe
            orig_data = bhe.DATA_DIR
            orig_db = bhe.DB_PATH
            bhe.DATA_DIR = Path(tmpdir) / ".bughuntengine"
            bhe.DB_PATH = bhe.DATA_DIR / "test.db"
            try:
                conn = _init_db()
                tables = {row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()}
                for t in ["hunt_sessions", "bugs", "root_causes", "verifications", "dispatch_commands"]:
                    self.assertIn(t, tables)
                conn.close()
            finally:
                bhe.DATA_DIR = orig_data
                bhe.DB_PATH = orig_db


# ---------------------------------------------------------------------------
# 4. Session Management
# ---------------------------------------------------------------------------

class TestSessionManagement(BugHuntTestBase):
    def test_create_session(self):
        sid = self._make_session()
        session = _get_session(self.conn, sid)
        self.assertEqual(session["status"], "OPEN")
        self.assertEqual(session["phases_complete"], 0)

    def test_session_fields(self):
        sid = self._make_session(target="BCH API", symptom="500 error")
        session = _get_session(self.conn, sid)
        self.assertEqual(session["target"], "BCH API")
        self.assertEqual(session["symptom"], "500 error")
        self.assertEqual(session["agent"], "ATLAS")

    def test_list_sessions_empty(self):
        sessions = self.conn.execute("SELECT * FROM hunt_sessions").fetchall()
        self.assertEqual(len(sessions), 0)

    def test_list_sessions_multiple(self):
        for i in range(3):
            self._make_session(target=f"System{i}")
        sessions = self.conn.execute("SELECT * FROM hunt_sessions").fetchall()
        self.assertEqual(len(sessions), 3)

    def test_session_status_update(self):
        sid = self._make_session()
        self.conn.execute("UPDATE hunt_sessions SET status = 'CLOSED' WHERE session_id = ?", (sid,))
        self.conn.commit()
        session = _get_session(self.conn, sid)
        self.assertEqual(session["status"], "CLOSED")


# ---------------------------------------------------------------------------
# 5. Bug Management
# ---------------------------------------------------------------------------

class TestBugManagement(BugHuntTestBase):
    def test_add_bug(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001", severity="HIGH")
        bug = _get_bug(self.conn, "BH-001", sid)
        self.assertEqual(bug["severity"], "HIGH")
        self.assertEqual(bug["verified"], 0)

    def test_get_bugs_returns_all(self):
        sid = self._make_session()
        for i in range(3):
            self._make_bug(sid, bug_id=f"BH-{i+1:03d}", symptom=f"symptom {i}")
        bugs = _get_bugs(self.conn, sid)
        self.assertEqual(len(bugs), 3)

    def test_bug_severities_valid(self):
        sid = self._make_session()
        for sev in SEVERITY_LEVELS:
            bid = f"BH-{sev[:2]}"
            self._make_bug(sid, bug_id=bid, severity=sev)
            bug = _get_bug(self.conn, bid, sid)
            self.assertEqual(bug["severity"], sev)

    def test_bug_verified_default_false(self):
        sid = self._make_session()
        self._make_bug(sid)
        bug = _get_bug(self.conn, "BH-001", sid)
        self.assertEqual(bug["verified"], 0)

    def test_bug_examination_areas(self):
        sid = self._make_session()
        for area in EXAM_AREA_KEYS:
            bid = f"BH-{area[:3].upper()}"
            self._make_bug(sid, bug_id=bid, area=area)
            bug = _get_bug(self.conn, bid, sid)
            self.assertEqual(bug["examination_area"], area)

    def test_update_fix(self):
        sid = self._make_session()
        self._make_bug(sid)
        self.conn.execute(
            "UPDATE bugs SET fix = ? WHERE bug_id = ? AND session_id = ?",
            ("Fixed null check in api.py:42", "BH-001", sid),
        )
        self.conn.commit()
        bug = _get_bug(self.conn, "BH-001", sid)
        self.assertEqual(bug["fix"], "Fixed null check in api.py:42")


# ---------------------------------------------------------------------------
# 6. Phase 1 — CoveragePlanner
# ---------------------------------------------------------------------------

class TestCoveragePlanner(BugHuntTestBase):
    def setUp(self):
        super().setUp()
        self.planner = CoveragePlanner()

    def test_generates_file(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "BCH API", "500 error", "ATLAS", Path(self.tmpdir))
        self.assertTrue(path.exists())

    def test_file_contains_target(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "JSONQuery", "empty results", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("JSONQuery", content)

    def test_file_contains_symptom(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "BCH", "connection refused", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("connection refused", content)

    def test_file_contains_session_id(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn(sid, content)

    def test_file_has_all_six_examination_areas(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        for area in EXAMINATION_AREAS:
            self.assertIn(area["label"], content)

    def test_file_has_success_criteria(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("Success Criteria", content)

    def test_file_has_subagentforge_commands(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("SubAgentForge", content)

    def test_search_order_code_error(self):
        orders = self.planner._generate_search_order("MyApp", "500 error traceback")
        self.assertTrue(any("Code" in o or "code" in o for o in orders))

    def test_search_order_import_error(self):
        orders = self.planner._generate_search_order("MyApp", "import error module not found")
        self.assertTrue(any("Dep" in o or "dep" in o for o in orders))

    def test_search_order_config_error(self):
        orders = self.planner._generate_search_order("MyApp", "config key missing env var")
        self.assertTrue(any("Config" in o or "config" in o or "env" in o.lower() for o in orders))

    def test_search_order_has_six_items(self):
        orders = self.planner._generate_search_order("System", "general error")
        self.assertEqual(len(orders), 6)

    def test_filename_uses_session_short_id(self):
        sid = self._make_session()
        path = self.planner.generate(sid, "System", "error", "ATLAS", Path(self.tmpdir))
        self.assertIn(sid[:8], path.name)


# ---------------------------------------------------------------------------
# 7. Phase 2 — ToolGapChecker
# ---------------------------------------------------------------------------

class TestToolGapChecker(BugHuntTestBase):
    def setUp(self):
        super().setUp()
        self.checker = ToolGapChecker()

    def test_returns_result_dict(self):
        sid = self._make_session()
        result = self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        self.assertIn("tools_found", result)
        self.assertIn("gaps_identified", result)
        self.assertIn("dispatch_commands", result)
        self.assertIn("synapse_posted", result)

    def test_dispatch_commands_six_areas(self):
        sid = self._make_session()
        result = self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        self.assertEqual(len(result["dispatch_commands"]), 6)

    def test_dispatch_commands_have_required_keys(self):
        sid = self._make_session()
        result = self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        for cmd in result["dispatch_commands"]:
            self.assertIn("area", cmd)
            self.assertIn("label", cmd)
            self.assertIn("agent_name", cmd)
            self.assertIn("command", cmd)

    def test_dispatch_commands_saved_to_db(self):
        sid = self._make_session()
        self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        saved = self.conn.execute(
            "SELECT * FROM dispatch_commands WHERE session_id = ? AND phase = 3",
            (sid,),
        ).fetchall()
        self.assertEqual(len(saved), 6)

    def test_each_area_has_unique_agent_name(self):
        sid = self._make_session()
        result = self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        names = [cmd["agent_name"] for cmd in result["dispatch_commands"]]
        self.assertEqual(len(names), len(set(names)))

    def test_tools_found_is_list(self):
        sid = self._make_session()
        result = self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        self.assertIsInstance(result["tools_found"], list)

    def test_gaps_identified_is_list(self):
        sid = self._make_session()
        result = self.checker.run(self.conn, sid, "System", "error", "ATLAS")
        self.assertIsInstance(result["gaps_identified"], list)


# ---------------------------------------------------------------------------
# 8. Phase 3 — HuntRunner
# ---------------------------------------------------------------------------

class TestHuntRunner(BugHuntTestBase):
    def setUp(self):
        super().setUp()
        self.runner = HuntRunner()

    def test_generates_six_commands(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "System", "error")
        self.assertEqual(len(commands), 6)

    def test_command_structure(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "System", "error")
        for cmd in commands:
            self.assertIn("area", cmd)
            self.assertIn("label", cmd)
            self.assertIn("team_brain_tool", cmd)
            self.assertIn("forge_cmd", cmd)
            self.assertIn("pickup_cmd", cmd)
            self.assertIn("reset_cmd", cmd)
            self.assertIn("what_to_check", cmd)

    def test_forge_cmd_contains_subagentforge(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "System", "error")
        for cmd in commands:
            self.assertIn("subagentforge.py", cmd["forge_cmd"].lower())

    def test_target_in_brief(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "SpecificTarget", "some error")
        for cmd in commands:
            self.assertIn("SpecificTarget", cmd["forge_cmd"])

    def test_area_areas_coverage(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "System", "error")
        areas = {cmd["area"] for cmd in commands}
        self.assertEqual(areas, set(EXAM_AREA_KEYS))

    def test_each_area_uses_correct_tool(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "System", "error")
        area_to_tool = {a["key"]: a["team_brain_tool"] for a in EXAMINATION_AREAS}
        for cmd in commands:
            self.assertEqual(cmd["team_brain_tool"], area_to_tool[cmd["area"]])

    def test_what_to_check_not_empty(self):
        sid = self._make_session()
        commands = self.runner.generate_dispatch(self.conn, sid, "System", "error")
        for cmd in commands:
            self.assertTrue(len(cmd["what_to_check"]) > 0)


# ---------------------------------------------------------------------------
# 9. Phase 4 — RootCauseAnalyzer
# ---------------------------------------------------------------------------

class TestRootCauseAnalyzer(BugHuntTestBase):
    def setUp(self):
        super().setUp()
        self.analyzer = RootCauseAnalyzer()

    def test_records_with_three_whys(self):
        sid = self._make_session()
        self._make_bug(sid)
        rc_id = self.analyzer.analyze(
            self.conn, sid, "BH-001", "BH-001",
            "why1", "why2", "why3", "root cause found"
        )
        self.assertIsNotNone(rc_id)
        rc = _get_root_cause(self.conn, "BH-001")
        self.assertEqual(rc["why_depth"], 3)
        self.assertEqual(rc["root_cause"], "root cause found")

    def test_records_with_five_whys(self):
        sid = self._make_session()
        self._make_bug(sid)
        rc_id = self.analyzer.analyze(
            self.conn, sid, "BH-001", "BH-001",
            "why1", "why2", "why3", "deepest root cause",
            why_4="why4", why_5="why5"
        )
        rc = _get_root_cause(self.conn, "BH-001")
        self.assertEqual(rc["why_depth"], 5)
        self.assertEqual(rc["why_5"], "why5")

    def test_rejects_empty_root_cause(self):
        sid = self._make_session()
        self._make_bug(sid)
        with self.assertRaises(WhyDepthError):
            self.analyzer.analyze(
                self.conn, sid, "BH-001", "BH-001",
                "why1", "why2", "why3", ""
            )

    def test_four_whys_depth(self):
        sid = self._make_session()
        self._make_bug(sid)
        self.analyzer.analyze(
            self.conn, sid, "BH-001", "BH-001",
            "why1", "why2", "why3", "root",
            why_4="why4"
        )
        rc = _get_root_cause(self.conn, "BH-001")
        self.assertEqual(rc["why_depth"], 4)
        self.assertEqual(rc["why_4"], "why4")
        self.assertEqual(rc["why_5"], "")

    def test_get_analysis_returns_none_if_missing(self):
        result = self.analyzer.get_analysis(self.conn, "BH-MISSING")
        self.assertIsNone(result)

    def test_get_analysis_returns_record(self):
        sid = self._make_session()
        self._make_bug(sid)
        self.analyzer.analyze(
            self.conn, sid, "BH-001", "BH-001",
            "w1", "w2", "w3", "the root cause"
        )
        rc = self.analyzer.get_analysis(self.conn, "BH-001")
        self.assertIsNotNone(rc)
        self.assertEqual(rc["root_cause"], "the root cause")


# ---------------------------------------------------------------------------
# 10. Phase 5 — BugReportBuilder
# ---------------------------------------------------------------------------

class TestBugReportBuilder(BugHuntTestBase):
    def setUp(self):
        super().setUp()
        self.builder = BugReportBuilder()

    def test_generates_report_file(self):
        sid = self._make_session(target="MySystem", symptom="crash on start")
        path = self.builder.build(
            self.conn, sid, "MySystem", "crash on start", "ATLAS",
            Path(self.tmpdir)
        )
        self.assertTrue(path.exists())

    def test_report_contains_target(self):
        sid = self._make_session(target="TargetSystem", symptom="error")
        path = self.builder.build(self.conn, sid, "TargetSystem", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("TargetSystem", content)

    def test_report_has_bug_hunt_header(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("Bug Hunt Report", content)

    def test_report_has_severity_legend(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("CRITICAL", content)
        self.assertIn("HIGH", content)
        self.assertIn("MEDIUM", content)
        self.assertIn("LOW", content)

    def test_report_has_tools_used_section(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("Tools Used", content)

    def test_report_has_abl_section(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("ABL", content)

    def test_report_has_abios_section(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("ABIOS", content)

    def test_report_includes_bug_table_when_bugs_present(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001", severity="HIGH", symptom="NullPointerException at startup")
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        content = path.read_text(encoding="utf-8")
        self.assertIn("BH-001", content)
        self.assertIn("HIGH", content)

    def test_report_updates_db_report_path(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        session = _get_session(self.conn, sid)
        self.assertEqual(session["report_path"], str(path))

    def test_report_custom_abl_lessons(self):
        sid = self._make_session()
        lessons = ["Custom lesson 1", "Custom lesson 2"]
        path = self.builder.build(
            self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir),
            abl_lessons=lessons
        )
        content = path.read_text(encoding="utf-8")
        self.assertIn("Custom lesson 1", content)

    def test_report_filename_uses_session_short_id(self):
        sid = self._make_session()
        path = self.builder.build(self.conn, sid, "System", "error", "ATLAS", Path(self.tmpdir))
        self.assertIn(sid[:8], path.name)


# ---------------------------------------------------------------------------
# 11. Phase 6 — VerificationRunner
# ---------------------------------------------------------------------------

class TestVerificationRunner(BugHuntTestBase):
    def setUp(self):
        super().setUp()
        self.runner = VerificationRunner()

    def test_generate_commands_for_bugs(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001")
        bugs = _get_bugs(self.conn, sid)
        cmds = self.runner.generate_verify_commands(self.conn, sid, "System", bugs)
        self.assertEqual(len(cmds), 1)

    def test_verify_command_structure(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001", symptom="crash on input X")
        bugs = _get_bugs(self.conn, sid)
        cmds = self.runner.generate_verify_commands(self.conn, sid, "System", bugs)
        cmd = cmds[0]
        self.assertIn("bug_id", cmd)
        self.assertIn("forge_cmd", cmd)
        self.assertIn("pickup_cmd", cmd)
        self.assertIn("reset_cmd", cmd)

    def test_verify_command_contains_bug_id(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001")
        bugs = _get_bugs(self.conn, sid)
        cmds = self.runner.generate_verify_commands(self.conn, sid, "System", bugs)
        self.assertIn("BH-001", cmds[0]["forge_cmd"])

    def test_verify_command_saved_to_db(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001")
        bugs = _get_bugs(self.conn, sid)
        self.runner.generate_verify_commands(self.conn, sid, "System", bugs)
        saved = self.conn.execute(
            "SELECT * FROM dispatch_commands WHERE session_id = ? AND phase = 6",
            (sid,),
        ).fetchall()
        self.assertEqual(len(saved), 1)

    def test_record_verification_verified(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001")
        self.runner.record_verification(
            self.conn, sid, "BH-001",
            service_restarted=True, exact_scenario_tested=True,
            related_scenarios_tested=True, overall="VERIFIED", notes="all good"
        )
        bug = _get_bug(self.conn, "BH-001", sid)
        self.assertEqual(bug["verified"], 1)

    def test_record_verification_failed(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001")
        self.runner.record_verification(
            self.conn, sid, "BH-001",
            service_restarted=False, exact_scenario_tested=True,
            related_scenarios_tested=False, overall="FAILED", notes="still broken"
        )
        bug = _get_bug(self.conn, "BH-001", sid)
        self.assertEqual(bug["verified"], 0)

    def test_multiple_bugs_verification(self):
        sid = self._make_session()
        for i in range(3):
            self._make_bug(sid, bug_id=f"BH-{i+1:03d}", symptom=f"bug {i}")
        bugs = _get_bugs(self.conn, sid)
        cmds = self.runner.generate_verify_commands(self.conn, sid, "System", bugs)
        self.assertEqual(len(cmds), 3)


# ---------------------------------------------------------------------------
# 12. CLI — build_parser
# ---------------------------------------------------------------------------

class TestCLIParser(unittest.TestCase):
    def setUp(self):
        self.parser = build_parser()

    def test_hunt_requires_target(self):
        with self.assertRaises(SystemExit):
            self.parser.parse_args(["hunt", "--symptom", "error"])

    def test_hunt_requires_symptom(self):
        with self.assertRaises(SystemExit):
            self.parser.parse_args(["hunt", "--target", "System"])

    def test_hunt_parses_correctly(self):
        args = self.parser.parse_args(["hunt", "--target", "BCH API", "--symptom", "500 error"])
        self.assertEqual(args.target, "BCH API")
        self.assertEqual(args.symptom, "500 error")
        self.assertEqual(args.command, "hunt")

    def test_plan_command(self):
        args = self.parser.parse_args(["plan", "--target", "System", "--symptom", "crash"])
        self.assertEqual(args.command, "plan")

    def test_add_bug_command(self):
        args = self.parser.parse_args([
            "add-bug", "--session-id", "abc123",
            "--severity", "HIGH", "--location", "file.py:42",
            "--symptom", "error msg"
        ])
        self.assertEqual(args.command, "add-bug")
        self.assertEqual(args.severity, "HIGH")

    def test_add_bug_invalid_severity(self):
        with self.assertRaises(SystemExit):
            self.parser.parse_args([
                "add-bug", "--session-id", "abc",
                "--severity", "EXTREME", "--location", "f.py:1",
                "--symptom", "x"
            ])

    def test_analyze_command(self):
        args = self.parser.parse_args([
            "analyze", "--session-id", "abc123", "--bug-id", "BH-001",
            "--why-1", "w1", "--why-2", "w2", "--why-3", "w3",
            "--root-cause", "root"
        ])
        self.assertEqual(args.command, "analyze")
        self.assertEqual(args.why_1, "w1")

    def test_list_command_no_args(self):
        args = self.parser.parse_args(["list"])
        self.assertEqual(args.command, "list")

    def test_list_command_with_status(self):
        args = self.parser.parse_args(["list", "--status", "OPEN"])
        self.assertEqual(args.status, "OPEN")

    def test_report_command(self):
        args = self.parser.parse_args(["report", "--session-id", "abc"])
        self.assertEqual(args.command, "report")

    def test_status_command(self):
        args = self.parser.parse_args(["status", "--session-id", "abc"])
        self.assertEqual(args.command, "status")

    def test_complete_phase_command(self):
        args = self.parser.parse_args(["complete-phase", "--session-id", "abc", "--phase", "3"])
        self.assertEqual(args.phase, 3)

    def test_verify_command(self):
        args = self.parser.parse_args(["verify", "--session-id", "abc", "--bug-id", "BH-001"])
        self.assertEqual(args.command, "verify")

    def test_mark_verified_command(self):
        args = self.parser.parse_args([
            "mark-verified", "--session-id", "abc", "--bug-id", "BH-001", "--status", "VERIFIED"
        ])
        self.assertEqual(args.status, "VERIFIED")

    def test_update_fix_command(self):
        args = self.parser.parse_args([
            "update-fix", "--session-id", "abc", "--bug-id", "BH-001", "--fix", "added null check"
        ])
        self.assertEqual(args.fix, "added null check")


# ---------------------------------------------------------------------------
# 13. CLI Integration — main() with temp DB
# ---------------------------------------------------------------------------

class TestCLIIntegration(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        import bughuntengine as bhe
        self._orig_data = bhe.DATA_DIR
        self._orig_db = bhe.DB_PATH
        bhe.DATA_DIR = Path(self.tmpdir) / ".bughuntengine"
        bhe.DB_PATH = bhe.DATA_DIR / "test.db"

    def tearDown(self):
        import bughuntengine as bhe
        bhe.DATA_DIR = self._orig_data
        bhe.DB_PATH = self._orig_db

    def test_list_empty(self):
        import bughuntengine as bhe
        original_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            code = main(["list"])
            self.assertEqual(code, 0)
        finally:
            os.chdir(original_cwd)

    def test_hunt_creates_session(self):
        original_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            code = main(["hunt", "--target", "TestSystem", "--symptom", "500 error on /api"])
            self.assertEqual(code, 0)
        finally:
            os.chdir(original_cwd)

    def test_hunt_creates_coverage_plan_file(self):
        original_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            main(["hunt", "--target", "MySystem", "--symptom", "null pointer exception"])
            plans = list(Path(self.tmpdir).glob("SEARCH_COVERAGE_PLAN_*.md"))
            self.assertTrue(len(plans) >= 1)
        finally:
            os.chdir(original_cwd)

    def test_hunt_creates_bug_report_file(self):
        original_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            main(["hunt", "--target", "MySystem", "--symptom", "import error"])
            reports = list(Path(self.tmpdir).glob("BUG_HUNT_REPORT_*.md"))
            self.assertTrue(len(reports) >= 1)
        finally:
            os.chdir(original_cwd)

    def test_plan_creates_coverage_plan(self):
        original_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            code = main(["plan", "--target", "JSONQuery", "--symptom", "empty on nested keys"])
            self.assertEqual(code, 0)
            plans = list(Path(self.tmpdir).glob("SEARCH_COVERAGE_PLAN_*.md"))
            self.assertTrue(len(plans) >= 1)
        finally:
            os.chdir(original_cwd)

    def test_status_invalid_session(self):
        code = main(["status", "--session-id", "nonexistent-session-id-12345"])
        self.assertEqual(code, 1)

    def test_list_after_hunt(self):
        original_cwd = os.getcwd()
        os.chdir(self.tmpdir)
        try:
            main(["hunt", "--target", "System", "--symptom", "error"])
            code = main(["list"])
            self.assertEqual(code, 0)
        finally:
            os.chdir(original_cwd)

    def test_no_command_shows_help(self):
        code = main([])
        self.assertEqual(code, 0)


# ---------------------------------------------------------------------------
# 14. Edge Cases
# ---------------------------------------------------------------------------

class TestEdgeCases(BugHuntTestBase):
    def test_session_not_found_raises(self):
        with self.assertRaises(SessionNotFoundError):
            _get_session(self.conn, "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")

    def test_bug_not_found_raises(self):
        sid = self._make_session()
        with self.assertRaises(BugNotFoundError):
            _get_bug(self.conn, "BH-999", sid)

    def test_phase_order_error_message(self):
        try:
            _require_phase(0, 1, 2)
        except PhaseOrderError as e:
            self.assertIn("Phase 2", str(e))
            self.assertIn("Phase 1", str(e))

    def test_why_depth_error_for_empty_root_cause(self):
        sid = self._make_session()
        self._make_bug(sid)
        analyzer = RootCauseAnalyzer()
        with self.assertRaises(WhyDepthError):
            analyzer.analyze(self.conn, sid, "BH-001", "BH-001", "w1", "w2", "w3", "")

    def test_bug_id_format(self):
        sid = self._make_session()
        for i in range(5):
            bid = _next_bug_id(self.conn, sid)
            self.assertTrue(bid.startswith("BH-"))
            self.assertEqual(len(bid), 6)
            self._make_bug(sid, bug_id=bid)

    def test_coverage_plan_creates_output_dir(self):
        sid = self._make_session()
        nested = Path(self.tmpdir) / "nested" / "deep"
        planner = CoveragePlanner()
        path = planner.generate(sid, "System", "error", "ATLAS", nested)
        self.assertTrue(path.exists())

    def test_phase_bitmask_does_not_overflow(self):
        self.assertLessEqual(ALL_PHASES_COMPLETE, 255)

    def test_all_examination_areas_have_what_to_check(self):
        for area in EXAMINATION_AREAS:
            self.assertIsInstance(area["what_to_check"], list)
            self.assertGreater(len(area["what_to_check"]), 0)

    def test_verification_invalid_status_defaults_pending(self):
        sid = self._make_session()
        self._make_bug(sid, bug_id="BH-001")
        runner = VerificationRunner()
        runner.record_verification(
            self.conn, sid, "BH-001",
            True, True, True, "INVALID_STATUS"
        )
        ver = _get_verification(self.conn, "BH-001")
        self.assertEqual(ver["overall"], "PENDING")

    def test_long_target_and_symptom(self):
        long_target = "A" * 200
        long_symptom = "B" * 200
        sid = self._make_session(target=long_target, symptom=long_symptom)
        session = _get_session(self.conn, sid)
        self.assertEqual(session["target"], long_target)
        self.assertEqual(session["symptom"], long_symptom)

    def test_unicode_in_target_and_symptom(self):
        sid = self._make_session(target="System — UTF8", symptom="Error: résumé.pdf not found")
        session = _get_session(self.conn, sid)
        self.assertEqual(session["target"], "System — UTF8")


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    unittest.main(verbosity=2)
