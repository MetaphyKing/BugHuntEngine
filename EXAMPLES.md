# BugHuntEngine — Examples
*10+ Working Examples with Expected Output*

---

## Example 1: Full Hunt — BCH API Error

**Scenario:** BCH API returns 500 on the /status endpoint after a recent deployment.

```powershell
python bughuntengine.py hunt `
  --target "BCH API backend" `
  --symptom "500 Internal Server Error on /api/status endpoint since deploy 2026-03-09"
```

**Expected output:**
```
══════════════════════════════════════════════════════════════
  BugHuntEngine v1.0.0 — Autonomous Bug Hunt Protocol Runner
══════════════════════════════════════════════════════════════
  Target:  BCH API backend
  Symptom: 500 Internal Server Error on /api/status endpoint
══════════════════════════════════════════════════════════════

── Phase 1: Coverage Plan ──────────────────────────────────
  ✓ Coverage plan: SEARCH_COVERAGE_PLAN_a1b2c3d4.md

── Phase 2: Tool Gap Check ─────────────────────────────────
  ✓ Tools available: 7
  ✓ No tool gaps found — all examination area tools available
  ✓ Phase 3 SubAgentForge dispatch commands generated (6 commands)

── Phase 3: The Hunt ───────────────────────────────────────
  Plan > Build > Test > Break > Optimize
  Dispatching 6 parallel hunting subagents:

  Area 1: Documentation (via LogHunter)
    • Is documentation accurate and current?
    ...

  SubAgentForge command:
  python ".../SubAgentForge/subagentforge.py" forge --agent HUNT_AGENT_DOCS ...
  ...

✓ Hunt session initialized. Session ID: a1b2c3d4
  Coverage plan: SEARCH_COVERAGE_PLAN_a1b2c3d4.md
  Bug report:    BUG_HUNT_REPORT_a1b2c3d4.md
```

**Files created:**
- `SEARCH_COVERAGE_PLAN_a1b2c3d4.md`
- `BUG_HUNT_REPORT_a1b2c3d4.md`

---

## Example 2: Plan Only — Quick Coverage Plan

**Scenario:** You want a coverage plan before committing to a full hunt session.

```powershell
python bughuntengine.py plan `
  --target "JSONQuery" `
  --symptom "nested key queries return empty array instead of values"
```

**Expected output:**
```
══════════════════════════════════════════════════════════════
  BugHuntEngine v1.0.0 ...
══════════════════════════════════════════════════════════════
✓ Coverage plan generated: SEARCH_COVERAGE_PLAN_f8e2a1b9.md
  Session ID: f8e2a1b9-...

  Run the full hunt with:
  bughuntengine hunt --target "JSONQuery" --symptom "nested key queries return empty..."
```

---

## Example 3: Add a Bug After Phase 3 Hunt

**Scenario:** Phase 3 hunters found a null check failure in `routes.py`.

```powershell
python bughuntengine.py add-bug `
  --session-id a1b2c3d4-f123-4567-89ab-cdef01234567 `
  --severity HIGH `
  --location "api/routes.py:142" `
  --symptom "get_user() returns None when user_id not in DB, causing 500 on /status" `
  --area code
```

**Expected output:**
```
✓ Bug added: BH-001
  Severity: HIGH
  Location: api/routes.py:142
  Symptom: get_user() returns None when user_id not in DB, causing 500 on /status

  Next: Add root cause analysis:
  bughuntengine analyze --session-id a1b2c3d4-... --bug-id BH-001 --why-1 "..." ...
```

---

## Example 4: CRITICAL Bug — Missing Config Key

**Scenario:** A second bug was found in the configuration area.

```powershell
python bughuntengine.py add-bug `
  --session-id a1b2c3d4-... `
  --severity CRITICAL `
  --location "config/settings.py:12" `
  --symptom "DATABASE_URL env var not validated at startup — app crashes at runtime instead of startup" `
  --area config
```

**Expected output:**
```
✓ Bug added: BH-002
  Severity: CRITICAL
  Location: config/settings.py:12
  Symptom: DATABASE_URL env var not validated at startup...
```

---

## Example 5: 5-Why Root Cause Analysis — 3 Levels

**Scenario:** Analyzing BH-001 (the null check failure).

```powershell
python bughuntengine.py analyze `
  --session-id a1b2c3d4-... `
  --bug-id BH-001 `
  --why-1 "get_user() returns None when user_id is not found in database" `
  --why-2 "The function was written to return None by convention, not by contract" `
  --why-3 "No return type annotation existed to enforce non-None return or exception" `
  --root-cause "Missing return type contract: get_user() must raise UserNotFoundError, never return None"
```

**Expected output:**
```
✓ Root cause analysis recorded for BH-001
  Why depth: 3 levels
  Root cause: Missing return type contract: get_user() must raise UserNotFoundError, never return None

  CRITICAL: Fix the ROOT CAUSE, not the symptom.
  After fixing, update bug with fix description:
  bughuntengine update-fix --session-id a1b2c3d4-... --bug-id BH-001 --fix "..."
```

---

## Example 6: 5-Why Root Cause Analysis — 5 Levels (Deep Dive)

**Scenario:** Analyzing BH-002 (the missing DATABASE_URL validation).

```powershell
python bughuntengine.py analyze `
  --session-id a1b2c3d4-... `
  --bug-id BH-002 `
  --why-1 "DATABASE_URL is read at import time without validation" `
  --why-2 "The settings module assumed all env vars would be present in all environments" `
  --why-3 "No environment schema existed to define required vs optional vars" `
  --why-4 "The original developer assumed production and dev would always have same vars" `
  --why-5 "There was no environment configuration standard or validation protocol in the project" `
  --root-cause "Missing env var validation schema and startup-time validation gate — add EnvGuard integration"
```

**Expected output:**
```
✓ Root cause analysis recorded for BH-002
  Why depth: 5 levels
  Root cause: Missing env var validation schema and startup-time validation gate
```

---

## Example 7: Rejected 5-Why — Empty Root Cause

**Scenario:** Attempting to submit analysis without a root cause.

```powershell
python bughuntengine.py analyze `
  --session-id a1b2c3d4-... `
  --bug-id BH-001 `
  --why-1 "something happened" `
  --why-2 "something else" `
  --why-3 "not sure" `
  --root-cause ""
```

**Expected output:**
```
5-Why Depth Error: Root cause cannot be empty.
Ask 'why' until you reach the bedrock cause that, if fixed, prevents recurrence.
```

---

## Example 8: Document the Fix

```powershell
python bughuntengine.py update-fix `
  --session-id a1b2c3d4-... `
  --bug-id BH-001 `
  --fix "Changed get_user() return type to raise UserNotFoundError(user_id) instead of returning None. Updated routes.py:142 to catch UserNotFoundError and return 404 instead of letting it propagate as 500."
```

**Expected output:**
```
✓ Fix recorded for BH-001: Changed get_user() return type to raise UserNotFoundError(u...

  Now verify the fix:
  bughuntengine verify --session-id a1b2c3d4-... --bug-id BH-001
```

---

## Example 9: Verify a Fix

```powershell
python bughuntengine.py verify --session-id a1b2c3d4-... --bug-id BH-001
```

**Expected output:**
```
── Phase 6: Verification ──────────────────────────────────────────
  Bug: BH-001 | Severity: HIGH
  Symptom: get_user() returns None when user_id not in DB...

  Verification checklist:
  1. ☐ Restart affected services
  2. ☐ Test the exact scenario that triggered the bug
  3. ☐ Test related scenarios that might be affected
  4. ☐ Mark VERIFIED only after successful test
  5. ☐ Document verification in Bug Report

  SubAgentForge verification command:
  python ".../SubAgentForge/subagentforge.py" forge --agent VERIFY_AGENT_BH_001 ...

  After verification, mark as verified:
  bughuntengine mark-verified --session-id a1b2c3d4-... --bug-id BH-001 --status VERIFIED
```

---

## Example 10: Mark Bug as Verified

```powershell
python bughuntengine.py mark-verified `
  --session-id a1b2c3d4-... `
  --bug-id BH-001 `
  --status VERIFIED `
  --notes "Restarted API. Tested /status with valid user_id (200 OK), invalid user_id (404 as expected), missing user_id (404 as expected). Bug resolved."
```

**Expected output:**
```
✓ VERIFIED: BH-001
```

When ALL bugs in a session are verified:
```
ALL BUGS VERIFIED -- Hunt session CLOSED!
  Regenerate final report: bughuntengine report --session-id a1b2c3d4-...
```

---

## Example 11: Session Status Check

```powershell
python bughuntengine.py status --session-id a1b2c3d4-...
```

**Expected output:**
```
Session: a1b2c3d4
  Target:  BCH API backend
  Symptom: 500 Internal Server Error on /api/status endpoint...
  Status:  OPEN
  Bugs:    2 total | 1 verified | 1 open

  Phases:
    ✓ Phase 1: COVERAGE PLAN
    ✓ Phase 2: TOOL GAP CHECK
    ✓ Phase 3: THE HUNT
    ✓ Phase 4: ROOT CAUSE ANALYSIS
    ✓ Phase 5: BUG REPORT
    ○ Phase 6: VERIFICATION

  Bugs:
    BH-001 | HIGH | RC:✓ | Verified:✓ | get_user() returns None when user_id...
    BH-002 | CRIT | RC:✓ | Verified:○ | DATABASE_URL env var not validated at...
```

---

## Example 12: List All Sessions

```powershell
python bughuntengine.py list
```

**Expected output:**
```
ID         Status   Bugs   Target                         Symptom
────────────────────────────────────────────────────────────────────────────────────────────────────
a1b2c3d4   OPEN     1/2    BCH API backend                500 Internal Server Error on /api/status
f8e2a1b9   OPEN     0/0    JSONQuery                      nested key queries return empty array
```

Filter by status:
```powershell
python bughuntengine.py list --status OPEN
python bughuntengine.py list --status CLOSED
```

---

## Example 13: Regenerate Final Bug Report

After all bugs are analyzed and verified:

```powershell
python bughuntengine.py report --session-id a1b2c3d4-...
```

**Expected output:**
```
✓ Bug Report regenerated: BUG_HUNT_REPORT_a1b2c3d4.md
```

**Report contains:**
- All bugs with severity, location, symptom, root cause, fix, verified status
- Full 5-Why chain per bug
- Tools used
- ABL Lessons Learned
- ABIOS Improvements Made
- Phase 3 SubAgentForge dispatch commands

---

## Example 14: Complete Phase Manually

After running Phase 3 SubAgentForge commands manually:

```powershell
python bughuntengine.py complete-phase --session-id a1b2c3d4-... --phase 3
```

**Expected output:**
```
✓ Phase 3 (THE HUNT) marked complete for session a1b2c3d4
```

---

## Full Workflow Summary

```powershell
# 1. Start hunt (creates session, runs phases 1-3 setup)
python bughuntengine.py hunt --target "MySystem" --symptom "error description"

# 2. Run Phase 3 SubAgentForge commands (shown in hunt output)
# ... (execute 6 parallel hunters) ...

# 3. Mark Phase 3 complete
python bughuntengine.py complete-phase --session-id <sid> --phase 3

# 4. Add each bug found
python bughuntengine.py add-bug --session-id <sid> --severity HIGH --location "file.py:42" --symptom "..."

# 5. Analyze each bug (5-Why)
python bughuntengine.py analyze --session-id <sid> --bug-id BH-001 --why-1 "..." --why-2 "..." --why-3 "..." --root-cause "..."

# 6. Apply fix (by agent), then document it
python bughuntengine.py update-fix --session-id <sid> --bug-id BH-001 --fix "..."

# 7. Verify each fix
python bughuntengine.py verify --session-id <sid> --bug-id BH-001

# 8. Mark as verified
python bughuntengine.py mark-verified --session-id <sid> --bug-id BH-001 --status VERIFIED

# 9. Regenerate final report
python bughuntengine.py report --session-id <sid>
```

---

*BugHuntEngine v1.0.0 | ATLAS (Team Brain) | March 2026*
