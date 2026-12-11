# JARVIS Automation, Scheduling, and Notification Architecture (Phase 11)

## 1. Overview

Phase 11 introduces a resilient background automation, task management, scheduling, reminder, and multi-channel notification engine for the JARVIS Windows Desktop Assistant.

The system is designed with the following core architectural principles:
- **Zero Unrestricted Execution**: Automation actions *never* bypass the JARVIS Security Framework. Actions route through `ToolRegistry` and `SecurityManager` with permission-level enforcement and confirmation gates.
- **Window-Independent Resilience**: Background scheduler and countdown timers run continuously via background threads within the JARVIS service lifecycle, surviving main window closing and minimizing.
- **Missed-Job Recovery**: Reliable recovery when the host PC wakes from sleep or offline state with configurable policies (`RUN_IMMEDIATELY`, `SKIP`, `RESCHEDULE`).
- **Quiet Hours & DND Policy**: Notification queueing and suppression during designated quiet periods with overnight time-range wraparound and urgent-alert override.
- **Natural Language Parsing**: Deterministic parser resolving relative times, absolute times, days of the week, and recurrences without LLM latency or hallucination.

---

## 2. Architecture Diagram

```
+-----------------------------------------------------------------------------------+
|                              JARVIS Application Core                              |
|                                                                                   |
|  +--------------------+     +---------------------+     +----------------------+  |
|  | NaturalTimeParser  |     |   TaskManager       |     |  ReminderManager     |  |
|  | (relative/absolute)|     | (status/priorities) |     |  (snooze/recurring)  |  |
|  +--------------------+     +---------------------+     +----------------------+  |
|            |                           |                           |              |
|            +-------------+-------------+-------------+-------------+              |
|                          |                           |                            |
|                          v                           v                            |
|              +-----------------------+   +-----------------------+                |
|              |     TimerManager      |   |   AutomationEngine    |                |
|              |  (countdown tracking) |   |  (Trigger-Cond-Action)|                |
|              +-----------------------+   +-----------------------+                |
|                          |                           |                            |
|                          +-------------+-------------+                            |
|                                        |                                          |
|                                        v                                          |
|                         +-----------------------------+                           |
|                         | BackgroundSchedulerService  |                           |
|                         | (evaluates triggers/missed) |                           |
|                         +-----------------------------+                           |
|                                        |                                          |
|                                        v                                          |
|                         +-----------------------------+                           |
|                         |     NotificationService     |                           |
|                         |  (desktop/voice/quiet hours)|                           |
|                         +-----------------------------+                           |
|                                        |                                          |
|               +------------------------+------------------------+                 |
|               |                                                 |                 |
|               v                                                 v                 |
|  +--------------------------+                     +----------------------------+  |
|  | Windows Toast / UI Alert |                     | Windows SAPI Voice / TTS   |  |
|  +--------------------------+                     +----------------------------+  |
+-----------------------------------------------------------------------------------+
```

---

## 3. Core Components

### 3.1 Task Management Subsystem (`app.automation.tasks`)
- **Model**: `Task` with fields `id`, `title`, `description`, `priority` (1=Low, 2=Medium, 3=High, 4=Critical), `status` (`pending`, `in_progress`, `completed`, `cancelled`), `due_date` (ISO UTC), `recurrence`, `created_at`, `updated_at`.
- **Repository**: `TaskRepository` in `app/database/repositories/tasks.py` backed by SQLite.
- **Overdue Detection**: Queries pending/in-progress tasks where `due_date < now_utc`.

### 3.2 Reminder Subsystem (`app.automation.reminders`)
- **Model**: `Reminder` with fields `id`, `title`, `target_time`, `recurrence_rule`, `is_snoozed`, `snooze_until`, `status` (`active`, `triggered`, `dismissed`), `category`.
- **Deduplication**: Prevents duplicate reminders created within 60 seconds with identical title and target timestamp.
- **Snoozing**: Supports snoozing reminders by arbitrary duration (default 10 minutes) without modifying the original schedule or recurrence rule.
- **Recurrence Advancement**: Supports `daily:HH:MM`, `weekday:HH:MM`, `weekly:DAY:HH:MM`, and `interval:Xm`.

### 3.3 Timer Subsystem (`app.automation.timers`)
- **Model**: `Timer` with `id`, `label`, `duration_seconds`, `remaining_seconds`, `status` (`running`, `paused`, `completed`, `cancelled`), `created_at`.
- **Operation**: Independent tick loop calculating exact remaining countdown. Alerts upon expiration and removes or marks completed.

### 3.4 Automation Engine (`app.automation.engine`)
- **Trigger-Condition-Action Pipeline**:
  1. **TriggerEvaluator**: Checks time-based triggers (`time`, `recurring`, `interval`) and event/metric triggers (`system_event`, `metric_threshold`).
  2. **ConditionEvaluator**: Evaluates compound conditions:
     - `cpu_above`, `ram_above`, `disk_above`
     - `battery_below`, `server_online`
     - Comparison operators: `==`, `!=`, `<`, `<=`, `>`, `>=`
  3. **ActionDispatcher**: Enforces security policies before dispatching:
     - `notification`: Dispatches toast/banner alert via `NotificationService`.
     - `voice`: Synthesizes spoken voice announcement via TTS.
     - `tool`: Executes verified registered tool in `ToolRegistry` through `SecurityManager`.
     - `open_url` / `launch_app`: Safe shortcuts routing through approved tools.

### 3.5 Persistent Background Scheduler (`app.automation.scheduler`)
- Periodic evaluation loop running on a background worker thread.
- **Missed Job Recovery**:
  - `RUN_IMMEDIATELY`: Executes all missed reminders or automation runs that were due while the system was offline/asleep.
  - `SKIP`: Advances recurring jobs to the next scheduled slot without retroactive triggering.
  - `RESCHEDULE`: Postpones missed jobs by a designated offset.

### 3.6 Multi-Channel Notification Service (`app.notifications.service`)
- **Channels**: `DESKTOP`, `VOICE`, `UI`, `ALL`.
- **Levels**: `INFO`, `SUCCESS`, `WARNING`, `ERROR`, `URGENT`.
- **Quiet Hours Policy (`QuietHoursPolicy`)**:
  - Configurable start and end time (e.g., `22:00` to `07:00`).
  - Correctly evaluates overnight periods spanning midnight.
  - Silences desktop and voice alerts; queues notifications in SQLite.
  - **Urgent Override**: `NotificationLevel.URGENT` bypasses Quiet Hours and delivers immediately.
  - **Flush**: Automatically delivers all queued notifications when Quiet Hours period ends.

---

## 4. Natural Time Parser Syntax

The `NaturalTimeParser` extracts structured dates, times, and recurrence rules from natural text:

| Natural Expression | Target Datetime | Recurrence Rule | Remainder Extracted |
|---|---|---|---|
| `"in 30 minutes to drink water"` | Now + 30m | `None` | `"drink water"` |
| `"in 2 hours take a break"` | Now + 2h | `None` | `"take a break"` |
| `"tomorrow at 9 AM to submit assignment"` | Tomorrow 09:00 | `None` | `"submit assignment"` |
| `"tonight at 8 PM backup database"` | Today 20:00 | `None` | `"backup database"` |
| `"every Monday at 8 AM to check my server"` | Next Monday 08:00 | `weekly:mon:08:00` | `"check my server"` |
| `"every weekday at 9:30 AM standup"` | Next Weekday 09:30 | `weekday:09:30` | `"standup"` |
| `"every 30 minutes stretch"` | Now + 30m | `interval:30m` | `"stretch"` |
| `"at 5"` | Clarification: `Did you mean 5:00 AM or 5:00 PM?` | `None` | `"at 5"` |

---

## 5. Security & Permission Boundaries

1. Automation rules cannot invoke raw shell commands, execute Python scripts, or access arbitrary file paths.
2. Every action defined in an automation rule executes via `ToolRegistry.execute_tool(tool_name, arguments, security_manager)`.
3. If an action invokes a `CONFIRM_REQUIRED` or `ADMIN_ONLY` tool, it is intercepted and evaluated against the active security profile.

---

## 6. Management UI (`AutomationManagerDialog`)

A 5-tab PySide6 dialog accessible from both the tray menu ("Automations & Tasks...") and the main window sidebar:
1. **Tasks Tab**: Create, edit, complete, delete, and filter tasks by priority or status. Shows overdue badges.
2. **Reminders Tab**: View active/scheduled reminders, snooze reminders, or dismiss them.
3. **Timers Tab**: Create countdown timers, monitor active countdowns, pause/resume, and cancel.
4. **Automations Tab**: View defined rules, toggle enabled state, inspect execution history.
5. **Quiet Hours Tab**: Configure start/end times, toggle enabled status, view queued notifications count.
