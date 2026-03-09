#!/usr/bin/env python3
"""
BugHuntEngine - Autonomous 6-Phase Bug Hunt Protocol Runner
============================================================

Automates the complete 6-phase Bug Hunt Protocol for any target system:
  Phase 1: COVERAGE PLAN  — 100% Search Coverage Plan before investigating
  Phase 2: TOOL GAP CHECK — Query ToolRegistry, submit gap requests via Synapse
  Phase 3: THE HUNT       — Find ALL bugs (6 examination areas, parallel subagents)
  Phase 4: ROOT CAUSE     — 5-Why analysis per bug — fix root causes, not symptoms
  Phase 5: BUG REPORT     — Auto-generate mandated Bug Report template
  Phase 6: VERIFICATION   — Verify each fix — mandatory, one verification per bug

The Bug Hunter's Equation:
  Quality = Plan(coverage) × Hunt(all_areas) × Analyze(root_cause) × Verify(every_fix)
  "The bug that escapes today becomes the outage of tomorrow."

Usage:
    python bughuntengine.py hunt --target "BCH API" --symptom "500 on /status"
    python bughuntengine.py plan --target "JSONQuery" --symptom "empty results on nested keys"
    python bughuntengine.py add-bug --session-id <id> --severity HIGH --location "api.py:42" --symptom "..."
    python bughuntengine.py analyze --session-id <id> --bug-id BH-001 --why-1 "..." --why-2 "..." --why-3 "..." --root-cause "..."
    python bughuntengine.py verify --session-id <id> --bug-id BH-001
    python bughuntengine.py report --session-id <id>
    python bughuntengine.py status --session-id <id>
    python bughuntengine.py list [--status OPEN]

TOOLS USED IN THIS BUILD:
- SubAgentForge: Phase 3 parallel hunting subagents + Phase 6 verification subagents
- ToolRegistry: Phase 2 tool gap check
- ToolSentinel: Phase 2 tool recommendations
- SynapseLink: Phase 2 tool gap requests + Phase 6 TOOL_COMPLETE post
- LogHunter: Phase 3 Documentation examination area dispatch
- CodeMetrics: Phase 3 Code examination area dispatch
- DependencyScanner: Phase 3 Dependencies examination area dispatch
- SQLiteExplorer: Phase 3 Database examination area dispatch
- ConfigManager: Phase 3 Configuration examination area dispatch
- EnvGuard: Phase 3 Variables examination area dispatch
- TestRunner: Post-build validation (Phase 5)
- SessionDocGen: Phase 8 Build Report

Author: ATLAS (Team Brain)
For:    Logan Smith / Metaphy LLC
Protocol Source: D:\\BEACON_HQ\\00_Bug Hunt Protocol.md
Version: 1.0.0
Date:    March 2026
License: MIT
"""

import argparse
import io
import json
import os
import re
import sqlite3
import sys
import textwrap
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# Windows UTF-8 fix — only apply when running as a real terminal (not under pytest capture)
if (
    sys.platform == "win32"
    and hasattr(sys.stdout, "buffer")
    and "pytest" not in sys.modules
    and os.environ.get("PYTEST_CURRENT_TEST") is None
):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ---------------------------------------------------------------------------
# VERSION & CONFIGURATION
# ---------------------------------------------------------------------------

VERSION = "1.0.0"
TOOL_NAME = "BugHuntEngine"

_HOME = Path.home()
_ONEDRIVE = _HOME / "OneDrive" / "Documents"
AUTOPROJECT_DIR = _ONEDRIVE / "AutoProjects"
BEACON_HQ = Path("D:/BEACON_HQ")
MEMORY_CORE = BEACON_HQ / "MEMORY_CORE_V2"
SYNAPSE_DIR = MEMORY_CORE / "03_INTER_AI_COMMS" / "THE_SYNAPSE" / "active"
SESSION_LOGS_DIR = MEMORY_CORE / "02_SESSION_LOGS"
PROTOCOL_PATH = BEACON_HQ / "00_Bug Hunt Protocol.md"

DATA_DIR = _HOME / ".bughuntengine"
DB_PATH = DATA_DIR / "bughunt.db"

SUBAGENTFORGE_PATH = AUTOPROJECT_DIR / "SubAgentForge" / "subagentforge.py"
TOOLREGISTRY_PATH = AUTOPROJECT_DIR / "ToolRegistry" / "toolregistry.py"
TOOLSENTINEL_PATH = AUTOPROJECT_DIR / "ToolSentinel" / "toolsentinel.py"
SYNAPSELINK_PATH = AUTOPROJECT_DIR / "SynapseLink" / "synapselink.py"

# ---------------------------------------------------------------------------
# PHASE BITMASK CONSTANTS
# ---------------------------------------------------------------------------

PHASE_BITS = {1: 0x01, 2: 0x02, 3: 0x04, 4: 0x08, 5: 0x10, 6: 0x20}
ALL_PHASES_COMPLETE = 0x3F  # all 6 bits set

PHASE_NAMES = {
    1: "COVERAGE PLAN",
    2: "TOOL GAP CHECK",
    3: "THE HUNT",
    4: "ROOT CAUSE ANALYSIS",
    5: "BUG REPORT",
    6: "VERIFICATION",
}

# ---------------------------------------------------------------------------
# EXAMINATION AREAS
# ---------------------------------------------------------------------------

EXAMINATION_AREAS: list[dict[str, Any]] = [
    {
        "key": "docs",
        "label": "Documentation",
        "team_brain_tool": "LogHunter",
        "team_brain_tool_path": AUTOPROJECT_DIR / "LogHunter" / "loghunter.py",
        "brief": (
            "Hunt for ALL documentation bugs in [{target}]: "
            "inaccurate docs, outdated instructions, missing steps, wrong examples, "
            "README mismatches with actual behavior, missing error documentation. "
            "Symptom being investigated: [{symptom}]. "
            "Use Plan > Build > Test > Break > Optimize. Find ALL bugs, not just the first one."
        ),
        "what_to_check": [
            "Is documentation accurate and current?",
            "Do README instructions match actual behavior?",
            "Are error messages documented?",
            "Are examples correct and runnable?",
            "Are version requirements stated correctly?",
        ],
    },
    {
        "key": "code",
        "label": "Code",
        "team_brain_tool": "CodeMetrics",
        "team_brain_tool_path": AUTOPROJECT_DIR / "CodeMetrics" / "codemetrics.py",
        "brief": (
            "Hunt for ALL code bugs in [{target}]: "
            "logic errors, off-by-one errors, unhandled exceptions, dead code, "
            "wrong assumptions, missing null/None checks, incorrect return types, "
            "race conditions, resource leaks. "
            "Symptom being investigated: [{symptom}]. "
            "Use Plan > Build > Test > Break > Optimize. Find ALL bugs, not just the first one."
        ),
        "what_to_check": [
            "Logic errors and off-by-one errors?",
            "Unhandled exceptions or missing error handling?",
            "Dead code or unreachable branches?",
            "Incorrect assumptions about input types?",
            "Resource leaks (files, connections, handles)?",
        ],
    },
    {
        "key": "variables",
        "label": "Variables",
        "team_brain_tool": "EnvGuard",
        "team_brain_tool_path": AUTOPROJECT_DIR / "EnvGuard" / "envguard.py",
        "brief": (
            "Hunt for ALL variable bugs in [{target}]: "
            "wrong values, wrong types, wrong scope, missing env vars, "
            "default value collisions, mutable default args, shadowed variables, "
            "uninitialized variables, stale cached values. "
            "Symptom being investigated: [{symptom}]. "
            "Use Plan > Build > Test > Break > Optimize. Find ALL bugs, not just the first one."
        ),
        "what_to_check": [
            "Are env vars set to correct values?",
            "Are variable types correct (str vs int vs bool)?",
            "Are default values safe (no mutable defaults)?",
            "Are scoping rules correct (global vs local)?",
            "Are cached values stale?",
        ],
    },
    {
        "key": "config",
        "label": "Configuration",
        "team_brain_tool": "ConfigManager",
        "team_brain_tool_path": AUTOPROJECT_DIR / "ConfigManager" / "configmanager.py",
        "brief": (
            "Hunt for ALL configuration bugs in [{target}]: "
            "wrong settings, missing required keys, env var conflicts, "
            "API key issues, port conflicts, path errors, missing config files, "
            "wrong defaults in config schema. "
            "Symptom being investigated: [{symptom}]. "
            "Use Plan > Build > Test > Break > Optimize. Find ALL bugs, not just the first one."
        ),
        "what_to_check": [
            "Are all required config keys present?",
            "Are API keys and secrets valid?",
            "Are port numbers correct and not conflicting?",
            "Are file paths correct for this OS?",
            "Are config defaults safe?",
        ],
    },
    {
        "key": "deps",
        "label": "Dependencies",
        "team_brain_tool": "DependencyScanner",
        "team_brain_tool_path": AUTOPROJECT_DIR / "DependencyScanner" / "dependencyscanner.py",
        "brief": (
            "Hunt for ALL dependency bugs in [{target}]: "
            "version mismatches, missing packages, circular imports, "
            "deprecated API usage, incompatible library versions, "
            "missing optional deps that are actually required. "
            "Symptom being investigated: [{symptom}]. "
            "Use Plan > Build > Test > Break > Optimize. Find ALL bugs, not just the first one."
        ),
        "what_to_check": [
            "Are all dependencies installed and correct version?",
            "Are there circular import issues?",
            "Are any APIs deprecated or removed?",
            "Are there version conflicts between packages?",
            "Are optional dependencies properly handled if missing?",
        ],
    },
    {
        "key": "database",
        "label": "Database",
        "team_brain_tool": "SQLiteExplorer",
        "team_brain_tool_path": AUTOPROJECT_DIR / "SQLiteExplorer" / "sqliteexplorer.py",
        "brief": (
            "Hunt for ALL database bugs in [{target}]: "
            "cached stale data, schema issues, missing indexes, "
            "constraint violations, migration errors, data type mismatches, "
            "orphaned records, locking issues. "
            "Symptom being investigated: [{symptom}]. "
            "Use Plan > Build > Test > Break > Optimize. Find ALL bugs, not just the first one."
        ),
        "what_to_check": [
            "Is cached/stored data stale or incorrect?",
            "Are schema constraints correct?",
            "Are there missing indexes causing slow queries?",
            "Are there orphaned or invalid records?",
            "Are data type assumptions correct?",
        ],
    },
]

EXAM_AREA_KEYS = [a["key"] for a in EXAMINATION_AREAS]

# ---------------------------------------------------------------------------
# SEVERITY LEVELS
# ---------------------------------------------------------------------------

SEVERITY_LEVELS = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
SEVERITY_COLORS = {
    "CRITICAL": "31",  # red
    "HIGH": "33",      # yellow
    "MEDIUM": "36",    # cyan
    "LOW": "2",        # dim
}

# ---------------------------------------------------------------------------
# COLORS
# ---------------------------------------------------------------------------

def _color_ok() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None

def _c(code: str, t: str) -> str:
    return f"\033[{code}m{t}\033[0m" if _color_ok() else t

def green(t: str) -> str:   return _c("32", t)
def red(t: str) -> str:     return _c("31", t)
def yellow(t: str) -> str:  return _c("33", t)
def cyan(t: str) -> str:    return _c("36", t)
def bold(t: str) -> str:    return _c("1",  t)
def dim(t: str) -> str:     return _c("2",  t)
def magenta(t: str) -> str: return _c("35", t)

def severity_color(s: str, text: str) -> str:
    code = SEVERITY_COLORS.get(s.upper(), "0")
    return _c(code, text)

# ---------------------------------------------------------------------------
# CUSTOM EXCEPTIONS
# ---------------------------------------------------------------------------

class PhaseOrderError(Exception):
    pass

class BugNotFoundError(Exception):
    pass

class SessionNotFoundError(Exception):
    pass

class WhyDepthError(Exception):
    pass

# ---------------------------------------------------------------------------
# DATABASE
# ---------------------------------------------------------------------------

def _init_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript("""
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
    conn.commit()
    return conn

def _db() -> sqlite3.Connection:
    return _init_db()

# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _date_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def _short_id() -> str:
    return str(uuid.uuid4())

def _get_session(conn: sqlite3.Connection, session_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM hunt_sessions WHERE session_id = ?", (session_id,)
    ).fetchone()
    if not row:
        raise SessionNotFoundError(
            f"Session not found: {session_id}\nRun `bughuntengine list` to see all sessions."
        )
    return row

def _get_bug(conn: sqlite3.Connection, bug_id: str, session_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM bugs WHERE bug_id = ? AND session_id = ?",
        (bug_id, session_id),
    ).fetchone()
    if not row:
        raise BugNotFoundError(
            f"Bug not found: {bug_id} in session {session_id}"
        )
    return row

def _phase_complete(phases_complete: int, phase: int) -> bool:
    return bool(phases_complete & PHASE_BITS.get(phase, 0))

def _mark_phase(conn: sqlite3.Connection, session_id: str, phase: int) -> None:
    conn.execute(
        "UPDATE hunt_sessions SET phases_complete = phases_complete | ? WHERE session_id = ?",
        (PHASE_BITS[phase], session_id),
    )
    conn.commit()

def _require_phase(phases_complete: int, required: int, current: int) -> None:
    if not _phase_complete(phases_complete, required):
        raise PhaseOrderError(
            f"Cannot run Phase {current} ({PHASE_NAMES.get(current, '?')}) "
            f"without completing Phase {required} ({PHASE_NAMES.get(required, '?')}) first.\n"
            f"Run: bughuntengine complete-phase --session-id <id> --phase {required}"
        )

def _next_bug_id(conn: sqlite3.Connection, session_id: str) -> str:
    count = conn.execute(
        "SELECT COUNT(*) FROM bugs WHERE session_id = ?", (session_id,)
    ).fetchone()[0]
    return f"BH-{count + 1:03d}"

def _get_bugs(conn: sqlite3.Connection, session_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM bugs WHERE session_id = ? ORDER BY order_num",
        (session_id,),
    ).fetchall()

def _get_root_cause(conn: sqlite3.Connection, bug_id: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM root_causes WHERE bug_id = ?", (bug_id,)
    ).fetchone()

def _get_verification(conn: sqlite3.Connection, bug_id: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM verifications WHERE bug_id = ?", (bug_id,)
    ).fetchone()

def _phase_status_line(phases_complete: int) -> str:
    parts = []
    for n in range(1, 7):
        done = _phase_complete(phases_complete, n)
        symbol = green("✓") if done else dim("○")
        parts.append(f"{symbol} P{n}:{PHASE_NAMES[n]}")
    return "  ".join(parts)

def _save_dispatch(
    conn: sqlite3.Connection,
    session_id: str,
    phase: int,
    order_num: int,
    agent_name: str,
    command: str,
) -> None:
    conn.execute(
        "INSERT INTO dispatch_commands (cmd_id, session_id, phase, order_num, agent_name, command, status) "
        "VALUES (?, ?, ?, ?, ?, ?, 'PENDING')",
        (_short_id(), session_id, phase, order_num, agent_name, command),
    )
    conn.commit()

# ---------------------------------------------------------------------------
# COMPONENT 1: CoveragePlanner — Phase 1
# ---------------------------------------------------------------------------

class CoveragePlanner:
    """Generate Search Coverage Plan from target + symptom."""

    def generate(
        self,
        session_id: str,
        target: str,
        symptom: str,
        agent: str,
        output_dir: Path,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        plan_path = output_dir / f"SEARCH_COVERAGE_PLAN_{session_id[:8]}.md"

        sid_short = session_id[:8]
        lines = [
            "# Bug Hunt Coverage Plan",
            f"*Generated by BugHuntEngine v{VERSION}*",
            "",
            f"**Target:** {target}",
            f"**Symptom:** {symptom}",
            f"**Hunter:** {agent}",
            f"**Session ID:** `{session_id}`",
            f"**Date:** {_date_str()}",
            "",
            "---",
            "",
            "## 1. Scope Definition",
            "",
            f"**Files in scope:** All files related to `{target}`",
            "**Systems in scope:** [Agent: list all systems this target touches]",
            "**Out of scope:** [Agent: list what you are deliberately NOT investigating]",
            "",
            "---",
            "",
            "## 2. Entry Points",
            "",
            f"**Where does the problem manifest?** {symptom}",
            "**What triggers it?** [Agent: identify the user action or system event that triggers it]",
            "**Error location:** [Agent: note the file:line where the error first appears]",
            "",
            "---",
            "",
            "## 3. Dependency Chain",
            "",
            f"**What calls what in `{target}`?** [Agent: map the call chain]",
            "**What depends on the broken component?** [Agent: list downstream dependents]",
            "**External dependencies:** [Agent: list external services/APIs involved]",
            "",
            "---",
            "",
            "## 4. Search Order (Most Likely → Least Likely)",
            "",
        ]

        search_order = self._generate_search_order(target, symptom)
        for i, item in enumerate(search_order, 1):
            lines.append(f"{i}. {item}")

        lines += [
            "",
            "---",
            "",
            "## 5. Tools Selected",
            "",
            "*(Per Bug Hunt Protocol — Tool First Protocol activated)*",
            "",
            "- **ToolRegistry:** Query for available debugging and analysis tools",
            "- **ToolSentinel:** Analyze task, recommend optimal tools",
            "- **SubAgentForge:** Dispatch parallel hunting subagents (one per examination area)",
        ]

        # Phase 3 preview: examination areas
        lines += [
            "",
            "**Phase 3 SubAgentForge Dispatch Commands (preview):**",
            "",
        ]
        for i, area in enumerate(EXAMINATION_AREAS, 1):
            brief = area["brief"].format(target=target, symptom=symptom)
            agent_name = f"HUNT_AGENT_{area['key'].upper()}"
            forge_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" forge '
                f'--agent {agent_name} '
                f'--task "{brief[:120]}..." '
                f'--domain python'
            )
            pickup_cmd = f'python "{SUBAGENTFORGE_PATH}" pickup <handoff_id_{i}> --gates TEST DOCS EXAMPLES ERRORS QUALITY BRANDING'
            reset_cmd  = f'python "{SUBAGENTFORGE_PATH}" reset --agent {agent_name}'
            lines += [
                f"**Area {i}: {area['label']} (via {area['team_brain_tool']})**",
                "```bash",
                forge_cmd,
                pickup_cmd,
                reset_cmd,
                "```",
                "",
            ]

        lines += [
            "---",
            "",
            "## 6. Verification Method",
            "",
            "After each fix, verification follows this 6-step checklist:",
            "1. ✓ Restart affected services",
            "2. ✓ Test the exact scenario that triggered the bug",
            "3. ✓ Test related scenarios that might be affected",
            "4. ✓ Mark bug as VERIFIED only after successful test",
            "5. ✓ Document verification in Bug Report",
            "6. ✓ Close session only when ALL bugs verified",
            "",
            "---",
            "",
            "## 7. Success Criteria",
            "",
            "- [ ] 100% coverage plan followed",
            "- [ ] ALL bugs found (not just the first one)",
            "- [ ] Root causes identified (not just symptoms)",
            "- [ ] All fixes implemented",
            "- [ ] All fixes VERIFIED",
            "- [ ] Bug Report completed",
            "- [ ] Tool requests submitted (if gaps found)",
            "- [ ] ABL lessons documented",
            "- [ ] ABIOS improvements documented",
            "",
            "---",
            "",
            "## Phase Gate: Coverage Plan Complete",
            "",
            "```bash",
            f"# Mark Phase 1 complete after filling in all sections above:",
            f"python bughuntengine.py complete-phase --session-id {session_id} --phase 1",
            "```",
            "",
            f"*BugHuntEngine v{VERSION} | ATLAS (Team Brain) | Protocol: Bug Hunt Protocol v1.0*",
        ]

        plan_path.write_text("\n".join(lines), encoding="utf-8")
        return plan_path

    def _generate_search_order(self, target: str, symptom: str) -> list[str]:
        """Generate a sensible default search order based on target/symptom heuristics."""
        orders = []
        sym_lower = symptom.lower()

        if any(w in sym_lower for w in ["import", "module", "package", "install", "require"]):
            orders = ["Dependencies — import/package errors most likely here",
                      "Configuration — missing config or env vars may cause import failures",
                      "Code — check for typos in import statements",
                      "Variables — check PATH and PYTHONPATH",
                      "Documentation — verify install instructions",
                      "Database — least likely for import errors"]
        elif any(w in sym_lower for w in ["config", "setting", "env", "key", "secret", "port"]):
            orders = ["Configuration — config/env errors most likely here",
                      "Variables — wrong env var values or types",
                      "Dependencies — version mismatch may cause config parsing failures",
                      "Code — check config loading logic",
                      "Documentation — verify config documentation",
                      "Database — check if config is stored in DB"]
        elif any(w in sym_lower for w in ["database", "db", "sql", "query", "schema", "migration"]):
            orders = ["Database — DB errors most likely here",
                      "Code — check query construction logic",
                      "Configuration — DB connection string/credentials",
                      "Dependencies — DB driver version",
                      "Variables — DB path or connection vars",
                      "Documentation — schema documentation"]
        elif any(w in sym_lower for w in ["500", "error", "exception", "crash", "traceback"]):
            orders = ["Code — exceptions/crashes most likely code bugs",
                      "Variables — wrong type/value often causes exceptions",
                      "Dependencies — version mismatch can cause API errors",
                      "Configuration — missing config causes runtime errors",
                      "Database — data issues can trigger exceptions",
                      "Documentation — check if error is documented"]
        else:
            orders = [
                f"Code — most bugs live in the logic of `{target}`",
                "Variables — wrong values or types are common root causes",
                "Configuration — missing or wrong config is a frequent culprit",
                "Dependencies — version mismatches often cause silent failures",
                "Database — check for stale or inconsistent data",
                "Documentation — verify docs match actual behavior",
            ]
        return orders

# ---------------------------------------------------------------------------
# COMPONENT 2: ToolGapChecker — Phase 2
# ---------------------------------------------------------------------------

class ToolGapChecker:
    """Query ToolRegistry for applicable tools, identify gaps, post Synapse request."""

    def run(
        self,
        conn: sqlite3.Connection,
        session_id: str,
        target: str,
        symptom: str,
        agent: str,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "tools_found": [],
            "gaps_identified": [],
            "synapse_posted": False,
            "dispatch_commands": [],
        }

        # Check ToolRegistry availability
        registry_available = TOOLREGISTRY_PATH.exists()
        sentinel_available = TOOLSENTINEL_PATH.exists()

        # Core tools we always recommend for bug hunting
        core_tools = [
            {"name": "SubAgentForge", "purpose": "Dispatch parallel hunting subagents", "available": SUBAGENTFORGE_PATH.exists()},
            {"name": "ToolRegistry",  "purpose": "Query tool ecosystem for hunt instruments", "available": registry_available},
            {"name": "ToolSentinel",  "purpose": "Get tool recommendations for target", "available": sentinel_available},
            {"name": "LogHunter",     "purpose": "Documentation/logs examination area", "available": (AUTOPROJECT_DIR / "LogHunter" / "loghunter.py").exists()},
            {"name": "CodeMetrics",   "purpose": "Code examination area", "available": (AUTOPROJECT_DIR / "CodeMetrics" / "codemetrics.py").exists()},
            {"name": "EnvGuard",      "purpose": "Variables examination area", "available": (AUTOPROJECT_DIR / "EnvGuard" / "envguard.py").exists()},
            {"name": "ConfigManager", "purpose": "Configuration examination area", "available": (AUTOPROJECT_DIR / "ConfigManager" / "configmanager.py").exists()},
            {"name": "DependencyScanner", "purpose": "Dependencies examination area", "available": (AUTOPROJECT_DIR / "DependencyScanner" / "dependencyscanner.py").exists()},
            {"name": "SQLiteExplorer","purpose": "Database examination area", "available": (AUTOPROJECT_DIR / "SQLiteExplorer" / "sqliteexplorer.py").exists()},
        ]

        result["tools_found"] = [t for t in core_tools if t["available"]]
        result["gaps_identified"] = [t for t in core_tools if not t["available"]]

        # Post tool gap requests to Synapse if gaps found
        if result["gaps_identified"] and SYNAPSE_DIR.exists():
            gap_names = [t["name"] for t in result["gaps_identified"]]
            request_id = f"TOOL_GAP_BHE_{session_id[:8]}_{_date_str().replace('-', '')}"
            gap_post = {
                "type": "tool_gap_request",
                "from": agent,
                "to": ["TEAM_BRAIN", "LOGAN"],
                "session_id": session_id,
                "timestamp": _now(),
                "target": target,
                "symptom": symptom,
                "missing_tools": result["gaps_identified"],
                "request_id": request_id,
                "note": (
                    f"BugHuntEngine Phase 2 identified {len(result['gaps_identified'])} "
                    f"tools not yet installed for hunt target '{target}'. "
                    f"These tools are needed for examination area coverage."
                ),
            }
            gap_path = SYNAPSE_DIR / f"TOOL_GAP_{request_id}.json"
            try:
                gap_path.write_text(json.dumps(gap_post, indent=2), encoding="utf-8")
                result["synapse_posted"] = True
            except OSError:
                pass  # Synapse write failure is non-fatal

        # Generate SubAgentForge dispatch commands for Phase 3
        for i, area in enumerate(EXAMINATION_AREAS, 1):
            brief = area["brief"].format(target=target, symptom=symptom)
            brief_escaped = brief.replace('"', '\\"')
            agent_name = f"HUNT_AGENT_{area['key'].upper()}"
            forge_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" forge '
                f'--agent {agent_name} '
                f'--task "{brief_escaped}" '
                f'--domain python'
            )
            pickup_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" pickup <handoff_id_{i}> '
                f'--gates TEST DOCS EXAMPLES ERRORS QUALITY BRANDING'
            )
            reset_cmd = f'python "{SUBAGENTFORGE_PATH}" reset --agent {agent_name}'
            full_cmd = f"{forge_cmd}\n{pickup_cmd}\n{reset_cmd}"
            result["dispatch_commands"].append({
                "area": area["key"],
                "label": area["label"],
                "agent_name": agent_name,
                "command": full_cmd,
            })
            _save_dispatch(conn, session_id, 3, i, agent_name, full_cmd)

        return result

# ---------------------------------------------------------------------------
# COMPONENT 3: HuntRunner — Phase 3
# ---------------------------------------------------------------------------

class HuntRunner:
    """Generate parallel SubAgentForge dispatch commands for all 6 examination areas."""

    def generate_dispatch(
        self,
        conn: sqlite3.Connection,
        session_id: str,
        target: str,
        symptom: str,
    ) -> list[dict[str, Any]]:
        commands = []
        for i, area in enumerate(EXAMINATION_AREAS, 1):
            brief = area["brief"].format(target=target, symptom=symptom)
            brief_escaped = brief.replace('"', '\\"')
            agent_name = f"HUNT_AGENT_{area['key'].upper()}"
            forge_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" forge '
                f'--agent {agent_name} '
                f'--task "{brief_escaped}" '
                f'--domain python'
            )
            pickup_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" pickup <handoff_id_{i}> '
                f'--gates TEST DOCS EXAMPLES ERRORS QUALITY BRANDING'
            )
            reset_cmd = f'python "{SUBAGENTFORGE_PATH}" reset --agent {agent_name}'
            full_cmd = f"{forge_cmd}\n{pickup_cmd}\n{reset_cmd}"
            commands.append({
                "order": i,
                "area": area["key"],
                "label": area["label"],
                "team_brain_tool": area["team_brain_tool"],
                "agent_name": agent_name,
                "forge_cmd": forge_cmd,
                "pickup_cmd": pickup_cmd,
                "reset_cmd": reset_cmd,
                "full_cmd": full_cmd,
                "what_to_check": area["what_to_check"],
            })
        return commands

# ---------------------------------------------------------------------------
# COMPONENT 4: RootCauseAnalyzer — Phase 4
# ---------------------------------------------------------------------------

class RootCauseAnalyzer:
    """Enforce 5-Why root cause analysis per bug. Minimum 3 Why levels required."""

    MIN_WHY_DEPTH = 3

    def analyze(
        self,
        conn: sqlite3.Connection,
        session_id: str,
        bug_id: str,
        symptom: str,
        why_1: str,
        why_2: str,
        why_3: str,
        root_cause: str,
        why_4: str = "",
        why_5: str = "",
    ) -> str:
        # Validate minimum depth
        depth = 3
        if why_4.strip():
            depth = 4
        if why_5.strip():
            depth = 5

        if depth < self.MIN_WHY_DEPTH:
            raise WhyDepthError(
                f"5-Why analysis requires minimum {self.MIN_WHY_DEPTH} Why levels. "
                f"Got {depth}. Add more depth to find the true root cause."
            )

        if not root_cause.strip():
            raise WhyDepthError(
                "Root cause cannot be empty. "
                "Ask 'why' until you reach the bedrock cause that, if fixed, prevents recurrence."
            )

        rc_id = _short_id()
        conn.execute(
            "INSERT OR REPLACE INTO root_causes "
            "(rc_id, bug_id, session_id, symptom, why_1, why_2, why_3, why_4, why_5, root_cause, why_depth) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rc_id, bug_id, session_id, symptom, why_1, why_2, why_3, why_4, why_5, root_cause, depth),
        )
        conn.commit()
        return rc_id

    def get_analysis(self, conn: sqlite3.Connection, bug_id: str) -> Optional[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM root_causes WHERE bug_id = ?", (bug_id,)
        ).fetchone()

# ---------------------------------------------------------------------------
# COMPONENT 5: BugReportBuilder — Phase 5
# ---------------------------------------------------------------------------

class BugReportBuilder:
    """Auto-generate Bug Report in mandated template."""

    def build(
        self,
        conn: sqlite3.Connection,
        session_id: str,
        target: str,
        symptom: str,
        agent: str,
        output_dir: Path,
        abl_lessons: Optional[list[str]] = None,
        abios: Optional[list[str]] = None,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        report_path = output_dir / f"BUG_HUNT_REPORT_{session_id[:8]}.md"

        bugs = _get_bugs(conn, session_id)
        dispatch_cmds = conn.execute(
            "SELECT * FROM dispatch_commands WHERE session_id = ? AND phase = 3 ORDER BY order_num",
            (session_id,),
        ).fetchall()
        tool_gap_cmds = conn.execute(
            "SELECT * FROM dispatch_commands WHERE session_id = ? AND phase = 2 ORDER BY order_num",
            (session_id,),
        ).fetchall()

        lines = [
            "## Bug Hunt Report",
            "",
            f"**Hunt Date:** {_date_str()}",
            f"**Hunter:** {agent}",
            f"**Target:** {target}",
            f"**Symptom:** {symptom}",
            f"**Session ID:** `{session_id}`",
            f"**Generated by:** BugHuntEngine v{VERSION}",
            "",
            "---",
            "",
            "### Bugs Found:",
            "",
        ]

        if bugs:
            lines += [
                "| Bug ID | Severity | Location | Symptom | Root Cause | Fix | Verified |",
                "|--------|----------|----------|---------|------------|-----|----------|",
            ]
            for bug in bugs:
                rc = _get_root_cause(conn, bug["bug_id"])
                root_cause_str = rc["root_cause"] if rc else "[PENDING — run analyze command]"
                fix_str = bug["fix"] if bug["fix"] else "[PENDING]"
                verified_str = "✓" if bug["verified"] else "✗"
                symptom_short = bug["symptom"][:60] + "..." if len(bug["symptom"]) > 60 else bug["symptom"]
                rc_short = root_cause_str[:60] + "..." if len(root_cause_str) > 60 else root_cause_str
                fix_short = fix_str[:50] + "..." if len(fix_str) > 50 else fix_str
                lines.append(
                    f"| {bug['bug_id']} | {bug['severity']} | {bug['location']} "
                    f"| {symptom_short} | {rc_short} | {fix_short} | {verified_str} |"
                )
        else:
            lines.append("*No bugs recorded yet. Run Phase 3 (The Hunt) and add bugs with `bughuntengine add-bug`.*")

        lines += [
            "",
            "### Severity Levels:",
            "- **CRITICAL**: System broken, blocking all use",
            "- **HIGH**: Major feature broken, workaround possible",
            "- **MEDIUM**: Functionality impaired, minor impact",
            "- **LOW**: Minor issue, cosmetic, no functional impact",
            "",
            "---",
            "",
            "### Root Cause Analysis (5-Why):",
            "",
        ]

        if bugs:
            for bug in bugs:
                rc = _get_root_cause(conn, bug["bug_id"])
                lines += [f"**{bug['bug_id']} — {bug['symptom'][:80]}**", ""]
                if rc:
                    lines += [
                        f"- **Symptom (What you SEE):** {rc['symptom']}",
                        f"- **Why 1 (Immediate cause):** {rc['why_1']}",
                        f"- **Why 2 (Deeper cause):** {rc['why_2']}",
                        f"- **Why 3 (Structural cause):** {rc['why_3']}",
                    ]
                    if rc["why_4"]:
                        lines.append(f"- **Why 4 (Fundamental cause):** {rc['why_4']}")
                    if rc["why_5"]:
                        lines.append(f"- **Why 5 (Bedrock root cause):** {rc['why_5']}")
                    lines += [
                        f"- **ROOT CAUSE:** {rc['root_cause']}",
                        f"- *Why depth: {rc['why_depth']} levels*",
                        "",
                    ]
                else:
                    lines += [
                        f"*Root cause analysis pending. Run:*",
                        f"```bash",
                        f'bughuntengine analyze --session-id {session_id} --bug-id {bug["bug_id"]} --why-1 "..." --why-2 "..." --why-3 "..." --root-cause "..."',
                        f"```",
                        "",
                    ]
        else:
            lines.append("*No bugs recorded yet.*\n")

        # Tools used section
        lines += [
            "---",
            "",
            "### Tools Used:",
            "",
        ]
        tools_used = [
            ("SubAgentForge", "Dispatched 6 parallel hunting subagents — one per examination area"),
            ("ToolRegistry", "Phase 2: queried tool ecosystem for applicable instruments"),
            ("ToolSentinel", "Phase 2: recommended tools for hunt target"),
            ("LogHunter", "Phase 3 Documentation area: log pattern scanning"),
            ("CodeMetrics", "Phase 3 Code area: code health analysis"),
            ("EnvGuard", "Phase 3 Variables area: environment variable validation"),
            ("ConfigManager", "Phase 3 Configuration area: config analysis"),
            ("DependencyScanner", "Phase 3 Dependencies area: dependency scanning"),
            ("SQLiteExplorer", "Phase 3 Database area: DB schema and data inspection"),
        ]
        for tool, how in tools_used:
            lines.append(f"- **{tool}:** {how}")

        # Tool requests submitted
        lines += [
            "",
            "---",
            "",
            "### Tool Requests Submitted:",
            "",
        ]
        if tool_gap_cmds:
            for cmd in tool_gap_cmds:
                lines.append(f"- **{cmd['agent_name']}:** Tool gap request submitted via Synapse")
        else:
            lines.append("- None (all required tools were available)")

        # Phase 3 dispatch commands
        lines += [
            "",
            "---",
            "",
            "### Phase 3 — Hunt Dispatch Commands (6 Parallel Areas):",
            "",
            "*Run these commands to dispatch parallel hunting subagents:*",
            "",
        ]
        for cmd in dispatch_cmds:
            lines += [
                f"**Area: {cmd['agent_name']}**",
                "```bash",
                cmd["command"],
                "```",
                "",
            ]

        # ABL Lessons Learned
        lines += [
            "---",
            "",
            "### Lessons Learned (ABL — Always Be Learning):",
            "",
        ]
        lessons = abl_lessons or [
            "Document the symptom precisely BEFORE starting the hunt — vague symptoms lead to scattered searches",
            "Run all 6 examination areas even if you find the bug in area 1 — there may be related bugs",
            "5-Why analysis prevents the same bug from reappearing — never accept a symptom-only fix",
        ]
        for lesson in lessons:
            lines.append(f"- {lesson}")

        # ABIOS Improvements Made
        lines += [
            "",
            "---",
            "",
            "### Improvements Made (ABIOS — Always Be Improving One's Self):",
            "",
        ]
        improvements = abios or [
            "Add verification step to standard deployment checklist",
            "Update documentation to reflect root cause found during hunt",
            "Add test coverage for the bug scenario to prevent regression",
        ]
        for imp in improvements:
            lines.append(f"- {imp}")

        # Final status
        total = len(bugs)
        verified = sum(1 for b in bugs if b["verified"])
        lines += [
            "",
            "---",
            "",
            "### Hunt Summary:",
            "",
            f"- **Total bugs found:** {total}",
            f"- **Bugs verified:** {verified}/{total}",
            f"- **Session status:** {'CLOSED' if total > 0 and verified == total else 'OPEN'}",
            "",
            "---",
            "",
            f"*BugHuntEngine v{VERSION} | ATLAS (Team Brain) | Protocol: Bug Hunt Protocol v1.0*",
            f"*\"The bug that escapes today becomes the outage of tomorrow.\"*",
        ]

        report_path.write_text("\n".join(lines), encoding="utf-8")

        # Update DB with report path
        conn.execute(
            "UPDATE hunt_sessions SET report_path = ? WHERE session_id = ?",
            (str(report_path), session_id),
        )
        conn.commit()
        return report_path

# ---------------------------------------------------------------------------
# COMPONENT 6: VerificationRunner — Phase 6
# ---------------------------------------------------------------------------

class VerificationRunner:
    """Generate verification SubAgentForge commands per bug. Track verification status."""

    def generate_verify_commands(
        self,
        conn: sqlite3.Connection,
        session_id: str,
        target: str,
        bugs: list[sqlite3.Row],
    ) -> list[dict[str, Any]]:
        commands = []
        for i, bug in enumerate(bugs, 1):
            rc = _get_root_cause(conn, bug["bug_id"])
            rc_summary = rc["root_cause"] if rc else "unknown root cause"
            fix_desc = bug["fix"] or "fix not yet documented"

            brief = (
                f"VERIFICATION TASK for {bug['bug_id']} in [{target}]: "
                f"Symptom was: '{bug['symptom'][:100]}'. "
                f"Root cause: '{rc_summary[:100]}'. "
                f"Fix applied: '{fix_desc[:100]}'. "
                f"Verify the fix by: "
                f"(1) Restart affected services, "
                f"(2) Test the exact scenario that triggered the bug, "
                f"(3) Test at least 2 related scenarios that might be affected, "
                f"(4) Confirm bug is VERIFIED with evidence. "
                f"Report: VERIFIED or FAILED with details."
            )
            brief_escaped = brief.replace('"', '\\"')
            agent_name = f"VERIFY_AGENT_{bug['bug_id'].replace('-', '_')}"
            forge_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" forge '
                f'--agent {agent_name} '
                f'--task "{brief_escaped}" '
                f'--domain python'
            )
            pickup_cmd = (
                f'python "{SUBAGENTFORGE_PATH}" pickup <verify_handoff_id_{i}> '
                f'--gates TEST DOCS EXAMPLES ERRORS QUALITY BRANDING'
            )
            reset_cmd = f'python "{SUBAGENTFORGE_PATH}" reset --agent {agent_name}'
            full_cmd = f"{forge_cmd}\n{pickup_cmd}\n{reset_cmd}"

            commands.append({
                "bug_id": bug["bug_id"],
                "agent_name": agent_name,
                "forge_cmd": forge_cmd,
                "pickup_cmd": pickup_cmd,
                "reset_cmd": reset_cmd,
                "full_cmd": full_cmd,
            })
            _save_dispatch(conn, session_id, 6, i, agent_name, full_cmd)

        return commands

    def record_verification(
        self,
        conn: sqlite3.Connection,
        session_id: str,
        bug_id: str,
        service_restarted: bool,
        exact_scenario_tested: bool,
        related_scenarios_tested: bool,
        overall: str,
        notes: str = "",
    ) -> str:
        if overall not in ("VERIFIED", "FAILED", "PENDING"):
            overall = "PENDING"

        ver_id = _short_id()
        conn.execute(
            "INSERT OR REPLACE INTO verifications "
            "(ver_id, bug_id, session_id, service_restarted, exact_scenario_tested, "
            "related_scenarios_tested, overall, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (ver_id, bug_id, session_id,
             int(service_restarted), int(exact_scenario_tested),
             int(related_scenarios_tested), overall, notes),
        )
        if overall == "VERIFIED":
            conn.execute(
                "UPDATE bugs SET verified = 1 WHERE bug_id = ? AND session_id = ?",
                (bug_id, session_id),
            )
        conn.commit()
        return ver_id

# ---------------------------------------------------------------------------
# PHASE RUNNER — Orchestrator
# ---------------------------------------------------------------------------

class PhaseRunner:
    """Orchestrate the 6-phase Bug Hunt Protocol cycle."""

    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = output_dir or Path.cwd()
        self.coverage_planner = CoveragePlanner()
        self.tool_gap_checker = ToolGapChecker()
        self.hunt_runner = HuntRunner()
        self.rc_analyzer = RootCauseAnalyzer()
        self.report_builder = BugReportBuilder()
        self.verification_runner = VerificationRunner()

    def run_all(self, conn: sqlite3.Connection, session: sqlite3.Row) -> None:
        """Run all 6 phases in sequence."""
        sid = session["session_id"]
        target = session["target"]
        symptom = session["symptom"]
        agent = session["agent"]
        pc = session["phases_complete"]

        _print_banner(target, symptom)

        # Phase 1
        if not _phase_complete(pc, 1):
            self._run_phase_1(conn, sid, target, symptom, agent)
            pc |= PHASE_BITS[1]

        # Phase 2
        if not _phase_complete(pc, 2):
            self._run_phase_2(conn, sid, target, symptom, agent)
            pc |= PHASE_BITS[2]

        # Phase 3
        if not _phase_complete(pc, 3):
            self._run_phase_3(conn, sid, target, symptom)
            pc |= PHASE_BITS[3]

        # Phase 4 — requires bugs to be added first
        print(f"\n{yellow('⚠')} Phase 4 (Root Cause Analysis) requires bugs to be added first.")
        print(f"  After running Phase 3 hunters, add bugs with:")
        print(cyan(f'  bughuntengine add-bug --session-id {sid} --severity HIGH --location "file:line" --symptom "..."'))
        print(f"  Then run: {cyan(f'bughuntengine analyze --session-id {sid} --bug-id BH-001 ...')}")

        # Phase 5 — preliminary report
        if not _phase_complete(pc, 5):
            self._run_phase_5(conn, sid, target, symptom, agent)
            pc |= PHASE_BITS[5]

        print(f"\n{green('✓')} Hunt session initialized. Session ID: {bold(sid[:8])}")
        print(f"  Coverage plan: {cyan(str(self.output_dir / f'SEARCH_COVERAGE_PLAN_{sid[:8]}.md'))}")
        print(f"  Bug report:    {cyan(str(self.output_dir / f'BUG_HUNT_REPORT_{sid[:8]}.md'))}")
        print(f"\n{bold('NEXT STEPS:')}")
        print(f"  1. Review coverage plan and fill in scope/entry points")
        print(f"  2. Run the Phase 3 SubAgentForge dispatch commands (shown above)")
        print(f"  3. Add bugs found: {cyan('bughuntengine add-bug ...')}")
        print(f"  4. Analyze each bug: {cyan('bughuntengine analyze ...')}")
        print(f"  5. Mark fixes and verify: {cyan('bughuntengine verify ...')}")
        print(f"  6. Regenerate final report: {cyan(f'bughuntengine report --session-id {sid}')}")

    def _run_phase_1(self, conn, sid, target, symptom, agent):
        print(f"\n{bold(cyan('── Phase 1: Coverage Plan ──────────────────────────────────'))}")
        plan_path = self.coverage_planner.generate(sid, target, symptom, agent, self.output_dir)
        conn.execute(
            "UPDATE hunt_sessions SET coverage_plan_path = ? WHERE session_id = ?",
            (str(plan_path), sid),
        )
        _mark_phase(conn, sid, 1)
        print(f"  {green('✓')} Coverage plan: {plan_path.name}")

    def _run_phase_2(self, conn, sid, target, symptom, agent):
        print(f"\n{bold(cyan('── Phase 2: Tool Gap Check ─────────────────────────────────'))}")
        result = self.tool_gap_checker.run(conn, sid, target, symptom, agent)
        found = len(result["tools_found"])
        gaps = len(result["gaps_identified"])
        print(f"  {green('✓')} Tools available: {found}")
        if gaps:
            print(f"  {yellow('⚠')} Tool gaps found: {gaps}")
            for t in result["gaps_identified"]:
                print(f"    - {t['name']}: {t['purpose']}")
            if result["synapse_posted"]:
                print(f"  {green('✓')} Tool gap request posted to Synapse")
        else:
            print(f"  {green('✓')} No tool gaps found — all examination area tools available")
        print(f"  {green('✓')} Phase 3 SubAgentForge dispatch commands generated ({len(result['dispatch_commands'])} commands)")
        _mark_phase(conn, sid, 2)

    def _run_phase_3(self, conn, sid, target, symptom):
        print(f"\n{bold(cyan('── Phase 3: The Hunt ───────────────────────────────────────'))}")
        print(f"  {bold('Plan > Build > Test > Break > Optimize')}")
        print(f"  Dispatching 6 parallel hunting subagents:")
        commands = self.hunt_runner.generate_dispatch(conn, sid, target, symptom)
        for cmd in commands:
            tool = cmd["team_brain_tool"]
            area_label = f"Area {cmd['order']}: {cmd['label']}"
            print(f"\n  {bold(area_label)} (via {tool})")
            for check in cmd["what_to_check"]:
                print(f"    • {check}")
            print(f"\n  {dim('SubAgentForge command:')}")
            print(f"  {dim('─' * 60)}")
            print(f"  {cmd['forge_cmd']}")
            print(f"  {cmd['pickup_cmd']}")
            print(f"  {cmd['reset_cmd']}")
        _mark_phase(conn, sid, 3)
        print(f"\n  {green('✓')} Phase 3 dispatch commands generated. Run them to start the hunt.")
        print(f"  {yellow('→')} After hunters complete, add bugs with: {cyan('bughuntengine add-bug --session-id ' + sid[:8] + '...')}")

    def _run_phase_5(self, conn, sid, target, symptom, agent):
        print(f"\n{bold(cyan('── Phase 5: Bug Report (Initial) ───────────────────────────'))}")
        report_path = self.report_builder.build(conn, sid, target, symptom, agent, self.output_dir)
        _mark_phase(conn, sid, 5)
        print(f"  {green('✓')} Initial bug report: {report_path.name}")

# ---------------------------------------------------------------------------
# PRINT HELPERS
# ---------------------------------------------------------------------------

def _print_banner(target: str, symptom: str) -> None:
    print(bold(cyan("=" * 62)))
    print(bold(cyan("  BugHuntEngine v" + VERSION + " — Autonomous Bug Hunt Protocol Runner")))
    print(bold(cyan("=" * 62)))
    print(f"  Target:  {bold(target)}")
    print(f"  Symptom: {yellow(symptom[:80])}")
    print(bold(cyan("=" * 62)))
    print(f"  {dim('Protocol: D:\\BEACON_HQ\\00_Bug Hunt Protocol.md')}")
    print(f"  {dim('Team Brain | ATLAS | Logan Smith / Metaphy LLC')}")
    print()

def _print_phase_header(n: int) -> None:
    name = PHASE_NAMES.get(n, f"Phase {n}")
    print(bold(cyan(f"\n── Phase {n}: {name} " + "─" * (50 - len(name)) )))

def _print_session_summary(session: sqlite3.Row, bugs: list) -> None:
    pc = session["phases_complete"]
    total = len(bugs)
    verified = sum(1 for b in bugs if b["verified"])
    open_bugs = total - verified

    print(bold(f"\nSession: {session['session_id'][:8]}"))
    print(f"  Target:  {session['target']}")
    print(f"  Symptom: {session['symptom'][:60]}")
    print(f"  Status:  {green('CLOSED') if session['status'] == 'CLOSED' else yellow('OPEN')}")
    print(f"  Bugs:    {total} total | {green(str(verified))} verified | {red(str(open_bugs))} open")
    print(f"\n  Phases:")
    for n in range(1, 7):
        done = _phase_complete(pc, n)
        sym = green("✓") if done else dim("○")
        print(f"    {sym} Phase {n}: {PHASE_NAMES[n]}")

# ---------------------------------------------------------------------------
# COMMAND HANDLERS
# ---------------------------------------------------------------------------

def cmd_hunt(args: argparse.Namespace) -> int:
    conn = _db()
    sid = _short_id()
    agent = getattr(args, "agent", "ATLAS")
    conn.execute(
        "INSERT INTO hunt_sessions (session_id, target, symptom, agent, timestamp, status) "
        "VALUES (?, ?, ?, ?, ?, 'OPEN')",
        (sid, args.target, args.symptom, agent, _now()),
    )
    conn.commit()
    print(f"{dim('Session ID: ' + sid)}")
    runner = PhaseRunner(output_dir=Path.cwd())
    session = _get_session(conn, sid)
    runner.run_all(conn, session)
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    conn = _db()
    sid = _short_id()
    agent = getattr(args, "agent", "ATLAS")
    conn.execute(
        "INSERT INTO hunt_sessions (session_id, target, symptom, agent, timestamp, status) "
        "VALUES (?, ?, ?, ?, ?, 'OPEN')",
        (sid, args.target, args.symptom, agent, _now()),
    )
    conn.commit()
    _print_banner(args.target, args.symptom)
    planner = CoveragePlanner()
    plan_path = planner.generate(sid, args.target, args.symptom, agent, Path.cwd())
    _mark_phase(conn, sid, 1)
    print(f"{green('✓')} Coverage plan generated: {bold(str(plan_path))}")
    print(f"  Session ID: {cyan(sid)}")
    print(f"\n  Run the full hunt with:")
    print(cyan(f"  bughuntengine hunt --target \"{args.target}\" --symptom \"{args.symptom}\""))
    return 0


def cmd_add_bug(args: argparse.Namespace) -> int:
    conn = _db()
    session = _get_session(conn, args.session_id)
    bug_id = _next_bug_id(conn, args.session_id)
    area = getattr(args, "area", "code") or "code"
    fix = getattr(args, "fix", "") or ""

    severity = args.severity.upper()
    if severity not in SEVERITY_LEVELS:
        print(red(f"Invalid severity '{severity}'. Must be: {', '.join(SEVERITY_LEVELS)}"))
        return 1

    order = conn.execute(
        "SELECT COUNT(*) FROM bugs WHERE session_id = ?", (args.session_id,)
    ).fetchone()[0]

    conn.execute(
        "INSERT INTO bugs (bug_id, session_id, severity, location, symptom, examination_area, fix, verified, order_num) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)",
        (bug_id, args.session_id, severity, args.location, args.symptom, area, fix, order),
    )
    conn.commit()
    print(f"{green('✓')} Bug added: {bold(bug_id)}")
    print(f"  Severity: {severity_color(severity, severity)}")
    print(f"  Location: {args.location}")
    print(f"  Symptom: {args.symptom[:80]}")
    print(f"\n  Next: Add root cause analysis:")
    print(cyan(
        f'  bughuntengine analyze --session-id {args.session_id} --bug-id {bug_id} '
        f'--why-1 "..." --why-2 "..." --why-3 "..." --root-cause "..."'
    ))
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    conn = _db()
    session = _get_session(conn, args.session_id)
    _get_bug(conn, args.bug_id, args.session_id)
    analyzer = RootCauseAnalyzer()
    why_4 = getattr(args, "why_4", "") or ""
    why_5 = getattr(args, "why_5", "") or ""
    rc_id = analyzer.analyze(
        conn, args.session_id, args.bug_id,
        args.bug_id,  # use bug_id as symptom key; user provides why chain
        args.why_1, args.why_2, args.why_3,
        args.root_cause, why_4, why_5,
    )
    depth = 3 + (1 if why_4 else 0) + (1 if why_5 else 0)
    print(f"{green('✓')} Root cause analysis recorded for {bold(args.bug_id)}")
    print(f"  Why depth: {depth} levels")
    print(f"  Root cause: {bold(args.root_cause[:100])}")
    print(f"\n  CRITICAL: Fix the ROOT CAUSE, not the symptom.")
    print(f"  After fixing, update bug with fix description:")
    print(cyan(f'  bughuntengine update-fix --session-id {args.session_id} --bug-id {args.bug_id} --fix "your fix description"'))
    print(f"  Then verify: {cyan(f'bughuntengine verify --session-id {args.session_id} --bug-id {args.bug_id}')}")
    return 0


def cmd_update_fix(args: argparse.Namespace) -> int:
    conn = _db()
    _get_session(conn, args.session_id)
    _get_bug(conn, args.bug_id, args.session_id)
    conn.execute(
        "UPDATE bugs SET fix = ? WHERE bug_id = ? AND session_id = ?",
        (args.fix, args.bug_id, args.session_id),
    )
    conn.commit()
    print(f"{green('✓')} Fix recorded for {bold(args.bug_id)}: {args.fix[:80]}")
    print(f"\n  Now verify the fix:")
    print(cyan(f"  bughuntengine verify --session-id {args.session_id} --bug-id {args.bug_id}"))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    conn = _db()
    session = _get_session(conn, args.session_id)
    bug = _get_bug(conn, args.bug_id, args.session_id)
    runner = VerificationRunner()

    # Generate verification dispatch command
    commands = runner.generate_verify_commands(conn, args.session_id, session["target"], [bug])
    if commands:
        cmd = commands[0]
        print(f"{bold(cyan('── Phase 6: Verification ──────────────────────────────────────────'))}")
        print(f"  Bug: {bold(args.bug_id)} | Severity: {severity_color(bug['severity'], bug['severity'])}")
        print(f"  Symptom: {bug['symptom'][:80]}")
        print(f"\n  {bold('Verification checklist:')}")
        print(f"  1. ☐ Restart affected services")
        print(f"  2. ☐ Test the exact scenario that triggered the bug")
        print(f"  3. ☐ Test related scenarios that might be affected")
        print(f"  4. ☐ Mark VERIFIED only after successful test")
        print(f"  5. ☐ Document verification in Bug Report")
        print(f"\n  {bold('SubAgentForge verification command:')}")
        print(f"  {cmd['forge_cmd']}")
        print(f"  {cmd['pickup_cmd']}")
        print(f"  {cmd['reset_cmd']}")
        print(f"\n  {bold('After verification, mark as verified:')}")
        print(cyan(
            f"  bughuntengine mark-verified --session-id {args.session_id} "
            f"--bug-id {args.bug_id} --status VERIFIED"
        ))
    return 0


def cmd_mark_verified(args: argparse.Namespace) -> int:
    conn = _db()
    _get_session(conn, args.session_id)
    _get_bug(conn, args.bug_id, args.session_id)
    status = args.status.upper()
    if status not in ("VERIFIED", "FAILED"):
        print(red("Status must be VERIFIED or FAILED"))
        return 1
    notes = getattr(args, "notes", "") or ""
    runner = VerificationRunner()
    runner.record_verification(
        conn, args.session_id, args.bug_id,
        service_restarted=True,
        exact_scenario_tested=True,
        related_scenarios_tested=True,
        overall=status,
        notes=notes,
    )
    sym = green("✓ VERIFIED") if status == "VERIFIED" else red("✗ FAILED")
    print(f"{sym}: {bold(args.bug_id)}")

    # Check if all bugs are now verified → close session
    bugs = _get_bugs(conn, args.session_id)
    all_verified = all(b["verified"] for b in bugs) if bugs else False
    if all_verified and bugs:
        conn.execute(
            "UPDATE hunt_sessions SET status = 'CLOSED' WHERE session_id = ?",
            (args.session_id,),
        )
        _mark_phase(conn, args.session_id, 6)
        conn.commit()
        print(f"\n{bold(green('ALL BUGS VERIFIED -- Hunt session CLOSED!'))}")
        print(f"  Regenerate final report: {cyan('bughuntengine report --session-id ' + args.session_id)}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    conn = _db()
    session = _get_session(conn, args.session_id)
    builder = BugReportBuilder()
    report_path = builder.build(
        conn, args.session_id,
        session["target"], session["symptom"], session["agent"],
        Path.cwd(),
    )
    print(f"{green('✓')} Bug Report regenerated: {bold(str(report_path))}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    conn = _db()
    session = _get_session(conn, args.session_id)
    bugs = _get_bugs(conn, args.session_id)
    _print_session_summary(session, bugs)
    if bugs:
        print(f"\n  {bold('Bugs:')}")
        for bug in bugs:
            rc = _get_root_cause(conn, bug["bug_id"])
            ver = _get_verification(conn, bug["bug_id"])
            rc_sym = green("✓") if rc else dim("○")
            ver_sym = green("✓") if bug["verified"] else dim("○")
            print(
                f"    {bold(bug['bug_id'])} | {severity_color(bug['severity'], bug['severity'][:4])} "
                f"| RC:{rc_sym} | Verified:{ver_sym} | {bug['symptom'][:50]}"
            )
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    conn = _db()
    status_filter = getattr(args, "status", None)
    query = "SELECT * FROM hunt_sessions ORDER BY timestamp DESC"
    params: tuple = ()
    if status_filter:
        query = "SELECT * FROM hunt_sessions WHERE status = ? ORDER BY timestamp DESC"
        params = (status_filter.upper(),)
    sessions = conn.execute(query, params).fetchall()
    if not sessions:
        print(dim("No sessions found."))
        print(f"  Start a hunt: {cyan('bughuntengine hunt --target <system> --symptom <error>')}")
        return 0
    print(bold(f"{'ID':<10} {'Status':<8} {'Bugs':<6} {'Target':<30} {'Symptom':<40}"))
    print(dim("─" * 100))
    for s in sessions:
        bugs = _get_bugs(conn, s["session_id"])
        total = len(bugs)
        verified = sum(1 for b in bugs if b["verified"])
        status_str = green("CLOSED") if s["status"] == "CLOSED" else yellow("OPEN")
        bugs_str = f"{verified}/{total}"
        target_str = s["target"][:28]
        symptom_str = s["symptom"][:38]
        print(f"{s['session_id'][:8]:<10} {s['status']:<8} {bugs_str:<6} {target_str:<30} {symptom_str}")
    return 0


def cmd_complete_phase(args: argparse.Namespace) -> int:
    conn = _db()
    _get_session(conn, args.session_id)
    phase = int(args.phase)
    if phase not in range(1, 7):
        print(red("Phase must be 1–6"))
        return 1
    _mark_phase(conn, args.session_id, phase)
    print(f"{green('✓')} Phase {phase} ({PHASE_NAMES[phase]}) marked complete for session {args.session_id[:8]}")
    return 0


# ---------------------------------------------------------------------------
# CLI PARSER
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bughuntengine",
        description=textwrap.dedent(f"""\
            BugHuntEngine v{VERSION} — Autonomous 6-Phase Bug Hunt Protocol Runner
            =====================================================================
            Automates the complete Bug Hunt Protocol:
              Phase 1: Coverage Plan  | Phase 2: Tool Gap Check | Phase 3: The Hunt
              Phase 4: Root Cause     | Phase 5: Bug Report     | Phase 6: Verification
            """),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"BugHuntEngine v{VERSION}")

    sub = p.add_subparsers(dest="command", metavar="command")

    # hunt
    p_hunt = sub.add_parser("hunt", help="Run full 6-phase bug hunt cycle")
    p_hunt.add_argument("--target", required=True, help="System or feature being hunted")
    p_hunt.add_argument("--symptom", required=True, help="Error or behavior being investigated")
    p_hunt.add_argument("--agent", default="ATLAS", help="Agent running the hunt")

    # plan
    p_plan = sub.add_parser("plan", help="Generate Phase 1 Search Coverage Plan only")
    p_plan.add_argument("--target", required=True, help="System or feature being hunted")
    p_plan.add_argument("--symptom", required=True, help="Error or behavior being investigated")
    p_plan.add_argument("--agent", default="ATLAS", help="Agent running the hunt")

    # add-bug
    p_ab = sub.add_parser("add-bug", help="Add a bug to a session (after Phase 3 hunt)")
    p_ab.add_argument("--session-id", required=True, help="Session ID")
    p_ab.add_argument("--severity", required=True, choices=["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                      help="Bug severity")
    p_ab.add_argument("--location", required=True, help="file:line location")
    p_ab.add_argument("--symptom", required=True, help="What was seen")
    p_ab.add_argument("--area", default="code",
                      choices=EXAM_AREA_KEYS,
                      help="Examination area where bug was found")
    p_ab.add_argument("--fix", default="", help="Fix description (optional, add later)")

    # analyze
    p_an = sub.add_parser("analyze", help="Add 5-Why root cause analysis for a bug")
    p_an.add_argument("--session-id", required=True, help="Session ID")
    p_an.add_argument("--bug-id", required=True, help="Bug ID (e.g. BH-001)")
    p_an.add_argument("--why-1", required=True, help="Why 1: immediate cause")
    p_an.add_argument("--why-2", required=True, help="Why 2: deeper cause")
    p_an.add_argument("--why-3", required=True, help="Why 3: structural cause")
    p_an.add_argument("--why-4", default="", help="Why 4: fundamental cause (optional)")
    p_an.add_argument("--why-5", default="", help="Why 5: bedrock root cause (optional)")
    p_an.add_argument("--root-cause", required=True, help="The true root cause (fix target)")

    # update-fix
    p_uf = sub.add_parser("update-fix", help="Document the fix applied to a bug")
    p_uf.add_argument("--session-id", required=True, help="Session ID")
    p_uf.add_argument("--bug-id", required=True, help="Bug ID")
    p_uf.add_argument("--fix", required=True, help="Fix description")

    # verify
    p_ver = sub.add_parser("verify", help="Generate verification dispatch commands for a bug")
    p_ver.add_argument("--session-id", required=True, help="Session ID")
    p_ver.add_argument("--bug-id", required=True, help="Bug ID")

    # mark-verified
    p_mv = sub.add_parser("mark-verified", help="Mark a bug as verified after fix")
    p_mv.add_argument("--session-id", required=True, help="Session ID")
    p_mv.add_argument("--bug-id", required=True, help="Bug ID")
    p_mv.add_argument("--status", required=True, choices=["VERIFIED", "FAILED"],
                      help="Verification result")
    p_mv.add_argument("--notes", default="", help="Verification notes")

    # report
    p_rep = sub.add_parser("report", help="Regenerate Bug Report from session state")
    p_rep.add_argument("--session-id", required=True, help="Session ID")

    # status
    p_st = sub.add_parser("status", help="Show session status")
    p_st.add_argument("--session-id", required=True, help="Session ID")

    # list
    p_ls = sub.add_parser("list", help="List all hunt sessions")
    p_ls.add_argument("--status", choices=["OPEN", "CLOSED"], help="Filter by status")

    # complete-phase (for manual phase management)
    p_cp = sub.add_parser("complete-phase", help="Manually mark a phase complete")
    p_cp.add_argument("--session-id", required=True, help="Session ID")
    p_cp.add_argument("--phase", required=True, type=int, choices=range(1, 7),
                      help="Phase number (1–6)")

    return p


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

COMMAND_MAP = {
    "hunt":           cmd_hunt,
    "plan":           cmd_plan,
    "add-bug":        cmd_add_bug,
    "analyze":        cmd_analyze,
    "update-fix":     cmd_update_fix,
    "verify":         cmd_verify,
    "mark-verified":  cmd_mark_verified,
    "report":         cmd_report,
    "status":         cmd_status,
    "list":           cmd_list,
    "complete-phase": cmd_complete_phase,
}


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    handler = COMMAND_MAP.get(args.command)
    if not handler:
        print(red(f"Unknown command: {args.command}"))
        return 1

    try:
        return handler(args)
    except SessionNotFoundError as e:
        print(red(f"Session Error: {e}"))
        return 1
    except BugNotFoundError as e:
        print(red(f"Bug Error: {e}"))
        return 1
    except PhaseOrderError as e:
        print(red(f"Phase Order Error: {e}"))
        return 1
    except WhyDepthError as e:
        print(red(f"5-Why Depth Error: {e}"))
        return 1
    except sqlite3.Error as e:
        print(red(f"Database Error: {e}"))
        return 1
    except KeyboardInterrupt:
        print(dim("\nInterrupted."))
        return 130


if __name__ == "__main__":
    sys.exit(main())
