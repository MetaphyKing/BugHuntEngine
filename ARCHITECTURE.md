# Architecture — BugHuntEngine
*ATLAS (Team Brain) | Build Protocol V1.0 | Phase 3: Architecture Design*

**Version:** 1.0.0
**Date:** 2026-03-09
**Protocol Source:** `D:\BEACON_HQ\00_Bug Hunt Protocol.md`

---

## Overview

BugHuntEngine is a single-file Python CLI tool that automates the complete 6-phase Bug Hunt Protocol. It is **purely investigative** — it finds, analyzes, documents, and reports bugs; it does not modify code. Fixes are applied by the agent; BugHuntEngine verifies those fixes.

```
User/Agent  ──► CLI (argparse)
                    │
                    ▼
              SessionManager  ──────────────► SQLite DB (~/.bughuntengine/bughunt.db)
                    │
         ┌──────────┴────────────────────────────────────────────────────┐
         │                                                               │
         ▼                                                               ▼
   Phase Orchestrator                                            Synapse Integration
   (PhaseRunner)                                                 (post tool gap + TOOL_COMPLETE)
         │
    ┌────┴─────────────────────────────────────────────────────────────────────────────┐
    │         │           │              │              │              │               │
    ▼         ▼           ▼              ▼              ▼              ▼               ▼
Phase 1   Phase 2      Phase 3        Phase 4        Phase 5        Phase 6      Report
Coverage  ToolGap      TheHunt       RootCause       BugReport    Verification   Generator
Planner   Checker      Runner        Analyzer        Builder      Runner
    │         │           │              │              │              │
    ▼         ▼           ▼              ▼              ▼              ▼
SEARCH_   Synapse    SubAgentForge  5-Why enforcer  BUG_HUNT_     SubAgentForge
COVERAGE  tool gap   dispatch cmds  (min 3 whys)    REPORT.md     verify cmds
_PLAN.md  request    (6 areas)
```

---

## Components

### 1. SessionManager
**Purpose:** Create, load, persist, and close hunt sessions via SQLite.
**Inputs:** `target`, `symptom`, `agent`
**Outputs:** `session_id`, session row dict
**Key methods:** `create()`, `load()`, `list_sessions()`, `update_status()`
**Tools used:** SQLite (stdlib)

### 2. PhaseRunner
**Purpose:** Orchestrate the 6-phase cycle, enforce phase order via bitmask, delegate to phase workers.
**Inputs:** `session_id`, phase selection
**Outputs:** Phase completion flags written to DB
**Key methods:** `run_all()`, `run_phase(n)`, `require_phase(n)`
**Tools used:** All 6 phase components below

### 3. CoveragePlanner (Phase 1)
**Purpose:** Generate `SEARCH_COVERAGE_PLAN_{session_id[:8]}.md` from target + symptom.
**Inputs:** `session_id`, `target`, `symptom`, `agent`
**Outputs:** Coverage plan markdown file
**Subagent eligible:** NO
**Format sections:**
1. Target + Symptom
2. Scope Definition (files/systems in/out)
3. Entry Points
4. Dependency Chain
5. Search Order (Most → Least Likely)
6. Tools Selected (with ToolSentinel recommendations)
7. Verification Method

### 4. ToolGapChecker (Phase 2)
**Purpose:** Query ToolRegistry for tools applicable to hunt. Identify gaps. Generate Synapse tool request if gaps found.
**Inputs:** `session_id`, `target`, `symptom`
**Outputs:** Tool gap report (inline), optional Synapse JSON post
**Subagent eligible:** NO
**Logic:**
```
query ToolRegistry for category="utility,dev,monitoring"
→ score each tool for relevance to target/symptom
→ if high-relevance tool MISSING → generate Synapse TOOL_REQUEST JSON
→ always generates SubAgentForge dispatch commands for Phase 3
```

### 5. HuntRunner (Phase 3)
**Purpose:** Generate 6 parallel SubAgentForge dispatch commands — one per examination area. Also integrates Team Brain tools as hunt instruments.
**Inputs:** `session_id`, `target`, `symptom`
**Outputs:** 6 SubAgentForge `forge forge` commands (with scoped briefs), dispatch records in DB
**Subagent eligible:** YES (6 parallel)
**Examination Areas → Team Brain Tool Mapping:**
| Area | Team Brain Tool | SubAgent Brief |
|------|----------------|----------------|
| Documentation | LogHunter | "Hunt for ALL documentation bugs: inaccurate docs, outdated instructions, missing steps, wrong examples" |
| Code | CodeMetrics | "Hunt for ALL code bugs: logic errors, edge cases, unhandled exceptions, dead code, wrong assumptions" |
| Variables | EnvGuard | "Hunt for ALL variable bugs: wrong values, wrong types, wrong scope, missing env vars, default collisions" |
| Configuration | ConfigManager | "Hunt for ALL configuration bugs: wrong settings, missing keys, env var conflicts, API key issues" |
| Dependencies | DependencyScanner | "Hunt for ALL dependency bugs: version mismatches, missing packages, circular imports, deprecated APIs" |
| Database | SQLiteExplorer | "Hunt for ALL database bugs: cached stale data, schema issues, missing indexes, constraint violations" |

**Testing Method (Plan > Build > Test > Break > Optimize):**
Each dispatch brief includes the 5-step testing method instructions.

### 6. RootCauseAnalyzer (Phase 4)
**Purpose:** For each bug found, enforce 5-Why root cause analysis. Reject symptom-only fixes.
**Inputs:** `session_id`, `bug_id`, why answers (1–5)
**Outputs:** `root_causes` DB record per bug
**Subagent eligible:** NO
**Enforcement:** Minimum 3 Why levels required. Why depth validated before marking phase complete.
**5-Why Template:**
```
Symptom: What you SEE
Why 1: Immediate cause
Why 2: Deeper cause
Why 3: Structural cause
Why 4: Fundamental cause [optional]
Why 5: Bedrock root cause [optional]
Root Cause: The true fix target
```

### 7. BugReportBuilder (Phase 5)
**Purpose:** Auto-generate `BUG_HUNT_REPORT_{session_id[:8]}.md` in mandated template format.
**Inputs:** `session_id`, bugs table, root_causes table, verifications table
**Outputs:** `BUG_HUNT_REPORT_{session}.md`
**Subagent eligible:** NO
**Report Sections:**
1. Hunt metadata (date, hunter, target, session ID)
2. Bugs table (Bug ID | Severity | Location | Symptom | Root Cause | Fix | Verified)
3. Severity legend
4. Tools Used
5. Tool Requests Submitted (from Phase 2)
6. Lessons Learned (ABL)
7. Improvements Made (ABIOS)
8. SubAgentForge dispatch commands (for any bugs still needing fixes)

### 8. VerificationRunner (Phase 6)
**Purpose:** Generate verification SubAgentForge dispatch commands per bug. Track verification status.
**Inputs:** `session_id`, `bug_id`, fix description
**Outputs:** SubAgentForge verify commands, `verifications` DB records
**Subagent eligible:** YES (one per bug fix)
**Verification Checklist per bug:**
1. Restart affected services
2. Test exact scenario that triggered the bug
3. Test related scenarios
4. Mark VERIFIED only after successful test
5. Document in Bug Report

### 9. ReportGenerator
**Purpose:** Regenerate Bug Report from DB state on demand (`report` command).
**Inputs:** `session_id`
**Outputs:** Updated `BUG_HUNT_REPORT_{session}.md`

---

## Data Flow

```
hunt --target X --symptom Y
         │
         ▼
   SessionManager.create()  ──► DB: hunt_sessions (session_id, OPEN)
         │
         ▼
   Phase 1: CoveragePlanner
   ├── generates SEARCH_COVERAGE_PLAN_{sid}.md
   └── DB: phases_complete |= 0x01
         │
         ▼
   Phase 2: ToolGapChecker
   ├── queries ToolRegistry
   ├── optionally posts to Synapse (tool gap)
   └── DB: phases_complete |= 0x02
         │
         ▼
   Phase 3: HuntRunner
   ├── generates 6 SubAgentForge dispatch commands
   ├── prints them to stdout for agent to execute
   └── DB: phases_complete |= 0x04
         │
         ▼
   Phase 4: RootCauseAnalyzer (per bug)
   ├── 5-Why min 3 levels enforced
   ├── DB: root_causes records
   └── DB: phases_complete |= 0x08
         │
         ▼
   Phase 5: BugReportBuilder
   ├── generates BUG_HUNT_REPORT_{sid}.md
   ├── DB: report_path updated
   └── DB: phases_complete |= 0x10
         │
         ▼
   Phase 6: VerificationRunner (per bug)
   ├── generates verification SubAgentForge commands
   ├── DB: verifications records
   ├── DB: phases_complete |= 0x20
   └── DB: status = CLOSED (if all bugs verified)
```

---

## Phase Bitmask

| Phase | Bit | Hex |
|-------|-----|-----|
| 1 — Coverage Plan | bit 0 | 0x01 |
| 2 — Tool Gap Check | bit 1 | 0x02 |
| 3 — The Hunt | bit 2 | 0x04 |
| 4 — Root Cause Analysis | bit 3 | 0x08 |
| 5 — Bug Report | bit 4 | 0x10 |
| 6 — Verification | bit 5 | 0x20 |
| ALL COMPLETE | all 6 bits | 0x3F |

---

## CLI Command Map

| Command | Phases Run | Required Args | Optional Args |
|---------|-----------|---------------|--------------|
| `hunt` | 1–6 (full) | `--target`, `--symptom` | `--agent` |
| `plan` | 1 only | `--target`, `--symptom` | `--agent` |
| `add-bug` | adds bug record | `--session-id`, `--severity`, `--location`, `--symptom` | `--area`, `--fix` |
| `analyze` | 4 (5-Why) | `--session-id`, `--bug-id`, `--why-1..3` | `--why-4`, `--why-5`, `--root-cause` |
| `verify` | 6 (one bug) | `--session-id`, `--bug-id` | `--fix-description` |
| `report` | 5 (regen) | `--session-id` | — |
| `status` | — | `--session-id` | — |
| `list` | — | — | `--status` |

---

## Error Handling Strategy

| Error Class | How Caught | Response |
|-------------|-----------|----------|
| `SessionNotFoundError` | Custom exception | Clear message + suggest `list` command |
| `BugNotFoundError` | Custom exception | Clear message + suggest `list-bugs` |
| `PhaseOrderError` | Custom exception | Explain which phase is needed first + exact command to run |
| `WhyDepthError` | Custom exception | Reject 5-Why with < 3 levels, explain minimum requirement |
| SQLite errors | `try/except sqlite3.Error` | Log + graceful exit with message |
| File write errors | `try/except OSError` | Log + continue (non-fatal for report) |
| SubAgentForge not found | Path check at startup | Warning only — dispatch commands generated as strings regardless |
| ToolRegistry not found | Path check at startup | Warning + skip Phase 2 ToolRegistry integration |
| Unicode on Windows | `sys.stdout` wrapper | UTF-8 TextIOWrapper on win32 |

---

## Configuration Strategy

| What | Where | Default |
|------|-------|---------|
| DB path | `~/.bughuntengine/bughunt.db` | Auto-created |
| Output files | Current working directory | Per-session filenames |
| Synapse dir | `D:/BEACON_HQ/MEMORY_CORE_V2/.../active/` | Hard-coded constant |
| Session logs | `D:/BEACON_HQ/MEMORY_CORE_V2/02_SESSION_LOGS/` | Hard-coded constant |
| Agent name | `--agent` CLI arg | `ATLAS` |

---

## Code Organization (Single File Structure)

```python
bughuntengine.py
├── Docstring + usage
├── Imports (stdlib only: argparse, json, os, re, sqlite3, sys, textwrap, uuid, datetime, pathlib, typing, io)
├── VERSION & CONFIGURATION (constants, paths)
├── PHASE BITMASK CONSTANTS
├── EXAMINATION AREAS (6 areas with tool mappings and SubAgent briefs)
├── SEVERITY LEVELS
├── Colors (ANSI, Windows-safe)
├── Custom Exceptions (SessionNotFoundError, BugNotFoundError, PhaseOrderError, WhyDepthError)
├── Database layer (_init_db, _db, schema creation)
├── Helper functions (_now, _date_str, _get_session, _get_bug, _phase_complete, _mark_phase, _require_phase, _next_bug_id)
├── Component 1: CoveragePlanner (Phase 1)
├── Component 2: ToolGapChecker (Phase 2)
├── Component 3: HuntRunner (Phase 3)
├── Component 4: RootCauseAnalyzer (Phase 4)
├── Component 5: BugReportBuilder (Phase 5)
├── Component 6: VerificationRunner (Phase 6)
├── Component 7: ReportGenerator (on-demand)
├── Command handlers (cmd_hunt, cmd_plan, cmd_add_bug, cmd_analyze, cmd_verify, cmd_report, cmd_status, cmd_list)
├── CLI parser (build_parser)
└── main()
```

---

## Quality Gates Checklist (Pre-Implementation)

- [x] Architecture reviewed — no gaps, no ambiguities
- [x] All 6 phases spec'd with inputs/outputs
- [x] Data model complete (4 tables, all columns defined)
- [x] CLI commands fully specified
- [x] Error handling strategy defined for all failure modes
- [x] Tool integrations specified (which tool, which phase, how)
- [x] File structure defined
- [x] No external dependencies (stdlib only)
- [x] Windows UTF-8 encoding handled

---

*ATLAS (Team Brain) | Build Protocol V1.0 | Phase 3: Architecture Complete | 2026-03-09*
