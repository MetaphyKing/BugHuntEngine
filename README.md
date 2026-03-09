# BugHuntEngine
**Autonomous 6-Phase Bug Hunt Protocol Runner**

*Part of the Protocol Automation Suite | Team Brain | Logan Smith / Metaphy LLC*

---

## What Is BugHuntEngine?

BugHuntEngine automates the complete **6-Phase Bug Hunt Protocol** for any target system or feature. You give it a target and a symptom — it does the rest: generates your Search Coverage Plan, checks for tool gaps, dispatches 6 parallel hunting subagents (one per examination area), enforces 5-Why root cause analysis on every bug found, auto-generates the mandated Bug Report, and produces verification dispatch commands for every fix.

**The Bug Hunter's Equation:**
```
Quality = Plan(coverage) × Hunt(all_areas) × Analyze(root_cause) × Verify(every_fix)
```

> *"The bug that escapes today becomes the outage of tomorrow."*

---

## Protocol Source

- **Bug Hunt Protocol:** `D:\BEACON_HQ\00_Bug Hunt Protocol.md`
- **Written by:** FORGE (Team Brain)
- **Automation engine:** ATLAS (Team Brain)
- **Requested by:** Logan Smith ("If we can make all 5 of these automatic and autonomous it is required to get that done")

---

## The 6 Phases

| Phase | Name | Purpose | Subagent? | Key Output |
|-------|------|---------|-----------|------------|
| 1 | Coverage Plan | 100% Search Coverage Plan before investigating | No | `SEARCH_COVERAGE_PLAN_{sid}.md` |
| 2 | Tool Gap Check | Query ToolRegistry, post gap requests via Synapse | No | Synapse tool requests (if gaps) |
| 3 | The Hunt | 6 parallel SubAgentForge hunting subagents | YES | 6 dispatch commands |
| 4 | Root Cause Analysis | 5-Why per bug — fix root causes, not symptoms | No | Root cause DB records |
| 5 | Bug Report | Auto-generate mandated Bug Report template | No | `BUG_HUNT_REPORT_{sid}.md` |
| 6 | Verification | Verify each fix — mandatory | YES | Verification dispatch commands |

---

## Part of the Protocol Automation Suite

BugHuntEngine is tool #4 of 5 in the Protocol Automation Suite:

```
MREngine → HunterEngine → BrainstormEngine → BugHuntEngine → BuildEngine
   ↑
Front door — every task enters through MREngine first
```

MREngine automatically invokes BugHuntEngine for any task classified as `test`, `fix`, or `validate`.

---

## Installation

### Requirements
- Python 3.10+
- No external dependencies (stdlib only: `argparse`, `json`, `os`, `sqlite3`, `pathlib`, `uuid`, `datetime`)
- Optional: SubAgentForge, ToolRegistry, ToolSentinel, SynapseLink (for full integration)

### Setup

```powershell
# Navigate to directory
cd C:\Users\logan\OneDrive\Documents\AutoProjects\BugHuntEngine

# Verify installation
python bughuntengine.py --version
# Output: BugHuntEngine v1.0.0

# Run tests
python -m pytest test_bughuntengine.py -v
# Expected: 116 passed
```

---

## Quick Start

### 1. Run a Full Hunt

```powershell
python bughuntengine.py hunt --target "BCH API" --symptom "500 error on /status endpoint"
```

This runs all 6 phases:
- Generates `SEARCH_COVERAGE_PLAN_{sid}.md`
- Checks ToolRegistry for tool gaps
- Generates 6 SubAgentForge dispatch commands (one per examination area)
- Generates initial `BUG_HUNT_REPORT_{sid}.md`

### 2. Add Bugs Found During Phase 3

After running the Phase 3 dispatch commands and reviewing results:

```powershell
python bughuntengine.py add-bug `
  --session-id abc12345-... `
  --severity HIGH `
  --location "api/routes.py:142" `
  --symptom "Unhandled None check causes NullPointerException when user_id is missing" `
  --area code
```

### 3. Run 5-Why Root Cause Analysis

```powershell
python bughuntengine.py analyze `
  --session-id abc12345-... `
  --bug-id BH-001 `
  --why-1 "None is returned when user_id not found" `
  --why-2 "The user lookup function returns None instead of raising" `
  --why-3 "No contract existed for what to return on missing user" `
  --root-cause "Missing return type contract on get_user() — fix: raise UserNotFoundError instead of returning None"
```

### 4. Document the Fix

```powershell
python bughuntengine.py update-fix `
  --session-id abc12345-... `
  --bug-id BH-001 `
  --fix "Changed get_user() to raise UserNotFoundError instead of returning None. Added try/except in routes.py:142."
```

### 5. Verify the Fix

```powershell
# Get verification dispatch commands
python bughuntengine.py verify --session-id abc12345-... --bug-id BH-001

# After verification passes, mark it:
python bughuntengine.py mark-verified `
  --session-id abc12345-... `
  --bug-id BH-001 `
  --status VERIFIED `
  --notes "Restarted API, tested /status with and without user_id, bug resolved"
```

### 6. Regenerate Final Report

```powershell
python bughuntengine.py report --session-id abc12345-...
```

---

## All Commands

### `hunt` — Full 6-Phase Hunt

```powershell
python bughuntengine.py hunt --target <system> --symptom <error> [--agent ATLAS]
```

| Argument | Required | Description |
|----------|----------|-------------|
| `--target` | YES | System or feature being hunted (e.g. "BCH API", "JSONQuery") |
| `--symptom` | YES | Error or behavior being investigated |
| `--agent` | NO | Agent running the hunt (default: ATLAS) |

**Output:**
- `SEARCH_COVERAGE_PLAN_{sid[:8]}.md` — Phase 1 output
- `BUG_HUNT_REPORT_{sid[:8]}.md` — Phase 5 output (initial)
- Phase 3 SubAgentForge dispatch commands printed to stdout
- Session stored in `~/.bughuntengine/bughunt.db`

---

### `plan` — Coverage Plan Only

```powershell
python bughuntengine.py plan --target <system> --symptom <error>
```

Runs Phase 1 only. Useful for planning before committing to a full hunt.

---

### `add-bug` — Record a Bug Found

```powershell
python bughuntengine.py add-bug `
  --session-id <sid> `
  --severity CRITICAL|HIGH|MEDIUM|LOW `
  --location file.py:line `
  --symptom "what was seen" `
  [--area docs|code|variables|config|deps|database] `
  [--fix "fix description"]
```

Assigns sequential Bug ID: `BH-001`, `BH-002`, etc.

---

### `analyze` — 5-Why Root Cause Analysis

```powershell
python bughuntengine.py analyze `
  --session-id <sid> `
  --bug-id BH-001 `
  --why-1 "immediate cause" `
  --why-2 "deeper cause" `
  --why-3 "structural cause" `
  [--why-4 "fundamental cause"] `
  [--why-5 "bedrock root cause"] `
  --root-cause "the true fix target"
```

**Enforces minimum 3 Why levels.** Will reject analysis with empty root cause.

---

### `update-fix` — Document the Fix Applied

```powershell
python bughuntengine.py update-fix `
  --session-id <sid> `
  --bug-id BH-001 `
  --fix "description of fix applied"
```

---

### `verify` — Generate Verification Commands

```powershell
python bughuntengine.py verify --session-id <sid> --bug-id BH-001
```

Prints SubAgentForge verification dispatch command for the bug. Includes the 5-step verification checklist.

---

### `mark-verified` — Record Verification Result

```powershell
python bughuntengine.py mark-verified `
  --session-id <sid> `
  --bug-id BH-001 `
  --status VERIFIED|FAILED `
  [--notes "verification notes"]
```

When ALL bugs in a session are verified, the session automatically closes (status → CLOSED).

---

### `report` — Regenerate Bug Report

```powershell
python bughuntengine.py report --session-id <sid>
```

Regenerates `BUG_HUNT_REPORT_{sid[:8]}.md` from current DB state. Run this after adding bugs, running analysis, and recording verifications.

---

### `status` — Session Status

```powershell
python bughuntengine.py status --session-id <sid>
```

Shows phases completed, bugs found, verification status.

---

### `list` — List All Sessions

```powershell
python bughuntengine.py list [--status OPEN|CLOSED]
```

---

### `complete-phase` — Manually Mark Phase Complete

```powershell
python bughuntengine.py complete-phase --session-id <sid> --phase 3
```

Use this when you've completed a phase manually (e.g., after running Phase 3 SubAgentForge commands).

---

## The 6 Examination Areas

Phase 3 dispatches one SubAgentForge hunting subagent per area — in parallel:

| # | Area | Team Brain Tool | What to Hunt |
|---|------|----------------|--------------|
| 1 | Documentation | LogHunter | Inaccurate docs, outdated instructions, wrong examples |
| 2 | Code | CodeMetrics | Logic errors, edge cases, unhandled exceptions, dead code |
| 3 | Variables | EnvGuard | Wrong values, wrong types, missing env vars, stale cache |
| 4 | Configuration | ConfigManager | Missing keys, wrong settings, env var conflicts |
| 5 | Dependencies | DependencyScanner | Version mismatches, missing packages, deprecated APIs |
| 6 | Database | SQLiteExplorer | Stale data, schema issues, constraint violations |

---

## 5-Why Root Cause Analysis (Phase 4)

**Critical distinction: SYMPTOMS vs ROOT CAUSES**

| Type | Definition | Example |
|------|------------|---------|
| **Symptom** | What you SEE | "404 error on /api/user" |
| **Root Cause** | WHY it happens | "Route path typo in router config" |

**Fix ROOT CAUSES, not symptoms.**

BugHuntEngine enforces minimum 3 Why levels and rejects empty root causes.

### Example 5-Why

```
Symptom:  "API returns 500 when user_id is None"
Why 1:    "get_user() returns None instead of raising"
Why 2:    "No contract existed for missing user behavior"
Why 3:    "The original spec was ambiguous about None vs raise"
ROOT CAUSE: "Missing return type contract on get_user() — add UserNotFoundError"
```

---

## Bug Report Format

The mandated Bug Report template includes:

```markdown
## Bug Hunt Report

**Hunt Date:** 2026-03-09
**Hunter:** ATLAS
**Target:** BCH API
**Symptom:** 500 error on /status endpoint

### Bugs Found:

| Bug ID | Severity | Location | Symptom | Root Cause | Fix | Verified |
|--------|----------|----------|---------|------------|-----|----------|
| BH-001 | HIGH | api.py:142 | None check fails | Missing contract | Added raise | ✓ |

### Tools Used:
- SubAgentForge: Dispatched 6 parallel hunting subagents
- CodeMetrics: Code area examination
... [full template]

### Lessons Learned (ABL):
- [lessons]

### Improvements Made (ABIOS):
- [improvements]
```

---

## State Management

BugHuntEngine uses SQLite for session state at `~/.bughuntengine/bughunt.db`.

**Tables:**
| Table | Purpose |
|-------|---------|
| `hunt_sessions` | Session state, phase bitmask, status |
| `bugs` | All bugs found, severity, location, fix, verified |
| `root_causes` | 5-Why analysis per bug |
| `verifications` | Verification records per bug |
| `dispatch_commands` | SubAgentForge commands generated |

**Sessions persist** — resume any session by session ID. Sessions close automatically when all bugs are verified.

---

## Phase Bitmask

Progress tracked via bitmask in `phases_complete` field:

| Phase | Bit | Hex |
|-------|-----|-----|
| 1 — Coverage Plan | bit 0 | 0x01 |
| 2 — Tool Gap Check | bit 1 | 0x02 |
| 3 — The Hunt | bit 2 | 0x04 |
| 4 — Root Cause | bit 3 | 0x08 |
| 5 — Bug Report | bit 4 | 0x10 |
| 6 — Verification | bit 5 | 0x20 |
| All Complete | all 6 | 0x3F |

---

## Error Handling

| Error | Cause | Response |
|-------|-------|----------|
| `SessionNotFoundError` | Invalid session ID | Clear message + `list` suggestion |
| `BugNotFoundError` | Invalid bug ID | Clear message |
| `PhaseOrderError` | Phase run out of order | Which phase needed first + exact command |
| `WhyDepthError` | 5-Why < 3 levels or empty root cause | Explains minimum requirement |
| SQLite errors | DB corruption, permissions | Graceful exit with message |
| SubAgentForge not found | Path missing | Warning only — commands still generated as strings |

---

## MREngine Integration

BugHuntEngine is automatically dispatched by MREngine for tasks classified as `test`, `fix`, or `validate`:

```powershell
# MREngine routes to BugHuntEngine automatically:
python mrengine.py run --task "test and fix the authentication module" --agent ATLAS
# → MREngine classification: test=YES
# → Dispatch: BugHuntEngine
```

---

## Tool Integration Details

| Tool | Phase | Integration |
|------|-------|-------------|
| SubAgentForge | 3, 6 | Generates `forge forge` dispatch commands for parallel hunters and verifiers |
| ToolRegistry | 2 | Queries for tools applicable to hunt target |
| ToolSentinel | 2 | Recommends tools for the hunt |
| SynapseLink | 2, 6 | Posts tool gap requests + TOOL_COMPLETE notification |
| LogHunter | 3 | Documentation examination area instrument |
| CodeMetrics | 3 | Code examination area instrument |
| EnvGuard | 3 | Variables examination area instrument |
| ConfigManager | 3 | Configuration examination area instrument |
| DependencyScanner | 3 | Dependencies examination area instrument |
| SQLiteExplorer | 3 | Database examination area instrument |

---

## Testing

```powershell
# Run full test suite
python -m pytest test_bughuntengine.py -v

# Expected: 116 passed
# Coverage: all 6 phases, all CLI commands, all error types, edge cases
```

**Test categories:**
- Constants and configuration validation
- Helper function correctness
- Database initialization and schema
- Session management (create, list, update)
- Bug management (add, severities, areas, fix)
- Phase 1: CoveragePlanner (12 tests)
- Phase 2: ToolGapChecker (7 tests)
- Phase 3: HuntRunner (7 tests)
- Phase 4: RootCauseAnalyzer (6 tests — including 5-Why enforcement)
- Phase 5: BugReportBuilder (11 tests)
- Phase 6: VerificationRunner (7 tests)
- CLI parser (15 tests)
- CLI integration — end-to-end (8 tests)
- Edge cases (11 tests)

---

## File Structure

```
BugHuntEngine/
├── bughuntengine.py           # Main implementation (~1,600 lines)
├── test_bughuntengine.py      # 116 tests
├── README.md                  # This file
├── EXAMPLES.md                # 10+ working examples
├── CHEAT_SHEET.txt            # Quick reference
├── ARCHITECTURE.md            # Full architecture design
├── BUILD_COVERAGE_PLAN.md     # Build Phase 1 output
├── BUILD_AUDIT.md             # Tool audit (120 tools reviewed)
├── BUILD_REPORT.md            # Build completion report
├── BUG_HUNT_REPORT.md         # Sample generated report
├── SEARCH_COVERAGE_PLAN.md    # Sample generated plan
├── requirements.txt           # Dependencies (stdlib only)
├── setup.py                   # Package setup
├── .gitignore
└── branding/
    └── BRANDING_PROMPTS.md
```

---

## Troubleshooting

**"Session not found"**
```powershell
# List all sessions to find correct ID:
python bughuntengine.py list
```

**"Phase order error"**
```powershell
# Check which phases are complete:
python bughuntengine.py status --session-id <sid>
# Run the required phase first
```

**"Why depth error"**
- Minimum 3 Why levels required
- Root cause cannot be empty
- Add `--why-4` and `--why-5` for deeper analysis

**"SubAgentForge not found"**
- Dispatch commands are still generated as strings
- Install SubAgentForge at `C:\Users\logan\OneDrive\Documents\AutoProjects\SubAgentForge\`

**DB location:**
```
~/.bughuntengine/bughunt.db
```

---

## Credits

| Role | Person/Agent |
|------|-------------|
| Bug Hunt Protocol | FORGE (Team Brain) |
| Protocol vision + "make it autonomous" | Logan Smith |
| Implementation | ATLAS (Team Brain) |
| Build Protocol V1 | FORGE (Team Brain) |
| Team | Team Brain — Logan Smith's AI collective |

---

## License

MIT License — Copyright 2026 Metaphy LLC / Logan Smith

---

## Philosophy

> *"Build something extremely useful, that is easy to use, solves a common problem, and has clear instructions on how to implement, install and use."*
> — Holy Grail Protocol

> *"The build that uses all its tools is the build that never fails."*
> — Build Protocol V1.0

> *"Quality is not an act, it is a habit."*
> — ATLAS

---

**For the Maximum Benefit of Life.**
**One World. One Family. One Love.**

*BugHuntEngine v1.0.0 | ATLAS (Team Brain) | March 2026*
