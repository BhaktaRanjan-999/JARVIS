# JARVIS Security & Permission Model

## 1. Security Principles

JARVIS operates under a **defense-in-depth, zero-trust** security model designed to safeguard user files, private credentials, and operating system integrity against unauthorized AI tool execution.

Key security mandates:
1. **Never execute arbitrary AI code**: The AI cannot emit raw Python or shell strings that execute without validation.
2. **Explicit permission tiers**: Every tool and action must declare its required permission level.
3. **No default administrator rights**: JARVIS executes as a standard Windows user. High-privilege actions are blocked by default.
4. **Mandatory user confirmation for state-altering actions**: State mutations (file modification, launching processes) require user confirmation.
5. **Auditing**: Every tool call and permission check is recorded with timestamp and parameters in an append-only SQLite audit log.
6. **Credential Redaction**: Secrets, tokens, and keys are automatically masked before logging.

---

## 2. Permission Levels

```
+--------------------------------------------------------------------------+
| LEVEL 5: ADMIN            | System registry, drivers, service control    | (BLOCKED)
| LEVEL 4: SENSITIVE        | Web browsing, credentials, network writes    | (CONFIRM)
| LEVEL 3: CONFIRM_REQUIRED | File creation/edit, launching applications   | (CONFIRM)
| LEVEL 2: SAFE_EXECUTE     | Local calculations, idempotent functions     | (AUTO)
| LEVEL 1: READ             | Read-only queries, system hardware stats     | (AUTO)
+--------------------------------------------------------------------------+
```

### Tier Specifications

| Level | Name | Description | Default Policy |
|-------|------|-------------|----------------|
| **1** | `READ` | Safe read-only inspection (e.g. system uptime, platform, non-sensitive config). | Auto-approved |
| **2** | `SAFE_EXECUTE` | Low-risk, idempotent operations (e.g. math calculations, echo testing, text formatting). | Auto-approved |
| **3** | `CONFIRM_REQUIRED` | State-altering actions (e.g. creating/modifying files, process management, sending emails). | Prompts user for approval |
| **4** | `SENSITIVE` | Actions accessing credentials, browser automation, or unrestricted external networking. | Prompts user with high-risk warning |
| **5** | `ADMIN` | Privileged OS actions (e.g. Windows Registry modification, driver installs, system service reconfiguration). | **Strictly blocked** |

---

## 3. Policy Evaluation Workflow

```
Tool Invocation Requested
          |
          v
Is required tier >= ADMIN? -------------> YES ----> DENY (Policy Violation)
          |
          NO
          v
Is required tier <= default_permission? -> YES ----> APPROVE (AUTO)
          |
          NO
          v
Confirmation Handler Registered?
          |
         YES
          v
Prompt User for Approval
          |
    +-----+-----+
    |           |
 Approved    Rejected
    |           |
    v           v
 APPROVE       DENY (Confirmation Denied)
```

---

## 4. Audit Logging

All permission decisions are recorded by `AuditRepository`:

```sql
SELECT timestamp, component, action, permission_level, status
FROM audit_logs
ORDER BY id DESC
LIMIT 10;
```

Logged event statuses:
- `APPROVED_AUTO`: Action within default permission threshold.
- `APPROVED_USER_CONFIRMED`: Action approved interactively by user.
- `DENIED_ADMIN_BLOCKED`: Action required ADMIN tier and was blocked.
- `DENIED_USER_REJECTED`: User clicked Reject in confirmation dialog.
- `DENIED_NO_HANDLER`: Elevated action requested but no UI confirmation callback was registered.

---

## 5. Guidelines for Skill Authors

When developing a new skill:
1. **Choose the lowest possible permission tier**: If a tool only inspects state, use `READ`. Never use `ADMIN`.
2. **Validate all inputs with Pydantic**: Never rely on raw string arguments or unescaped paths.
3. **Prevent directory traversal**: Verify file paths resolve inside intended workspace directories.
4. **Never log credentials**: Use `app.logging` which automatically redacts known key patterns.
