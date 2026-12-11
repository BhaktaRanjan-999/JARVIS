"""Management dialog for Tasks, Reminders, Timers, Automations, and Quiet Hours."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.automation.models import TaskPriority, TaskStatus, TriggerType
from app.logging import get_logger

if TYPE_CHECKING:
    from app.core.lifecycle import ApplicationLifecycle

logger = get_logger("ui.automation")


class AutomationManagerDialog(QDialog):
    """Management dialog providing graphical control over tasks, reminders, timers, and automations."""

    def __init__(self, lifecycle: Optional["ApplicationLifecycle"] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lifecycle = lifecycle
        container = lifecycle.container if lifecycle else None

        self.task_manager = getattr(container, "task_manager", None)
        self.reminder_manager = getattr(container, "reminder_manager", None)
        self.timer_manager = getattr(container, "timer_manager", None)
        self.automation_engine = getattr(container, "automation_engine", None)
        self.notification_service = getattr(container, "notification_service", None)

        self.setWindowTitle("JARVIS - Tasks, Reminders & Automations")
        self.resize(860, 560)
        self._apply_styling()
        self._init_ui()

        # Auto-refresh timer for live timers and status updates
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._on_timer_tick)
        self.refresh_timer.start(1000)

        self.load_all()

    def _apply_styling(self) -> None:
        self.setStyleSheet("""
            QDialog {
                background-color: #0F172A;
                color: #E2E8F0;
                font-family: 'Segoe UI', sans-serif;
            }
            QLabel {
                color: #CBD5E1;
                font-size: 13px;
            }
            QTabWidget::pane {
                border: 1px solid #334155;
                background-color: #0F172A;
                border-radius: 8px;
            }
            QTabBar::tab {
                background: #1E293B;
                color: #94A3B8;
                padding: 8px 18px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                font-weight: 600;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background: #38BDF8;
                color: #0F172A;
            }
            QTableWidget {
                background-color: #1E293B;
                color: #F1F5F9;
                gridline-color: #334155;
                border: 1px solid #334155;
                border-radius: 6px;
                selection-background-color: #0284C7;
                selection-color: #FFFFFF;
            }
            QHeaderView::section {
                background-color: #0F172A;
                color: #94A3B8;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #334155;
                font-weight: 600;
            }
            QPushButton {
                background-color: #2563EB;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 6px 14px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1D4ED8;
            }
            QPushButton#secondaryBtn {
                background-color: #334155;
                color: #E2E8F0;
            }
            QPushButton#secondaryBtn:hover {
                background-color: #475569;
            }
            QPushButton#dangerBtn {
                background-color: #DC2626;
            }
            QPushButton#dangerBtn:hover {
                background-color: #B91C1C;
            }
            QLineEdit, QComboBox {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #334155;
                border-radius: 6px;
                padding: 6px 10px;
            }
        """)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        # Header
        header_layout = QHBoxLayout()
        title_label = QLabel("Automation & Task Subsystem")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #38BDF8;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        layout.addLayout(header_layout)

        # Tabs
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self.tab_tasks = QWidget()
        self.tab_reminders = QWidget()
        self.tab_timers = QWidget()
        self.tab_automations = QWidget()
        self.tab_quiet_hours = QWidget()

        self.tabs.addTab(self.tab_tasks, "Tasks")
        self.tabs.addTab(self.tab_reminders, "Reminders")
        self.tabs.addTab(self.tab_timers, "Timers")
        self.tabs.addTab(self.tab_automations, "Automations")
        self.tabs.addTab(self.tab_quiet_hours, "Quiet Hours")

        self._setup_tasks_tab()
        self._setup_reminders_tab()
        self._setup_timers_tab()
        self._setup_automations_tab()
        self._setup_quiet_hours_tab()

    # -------------------------------------------------------------------------
    # 1. Tasks Tab
    # -------------------------------------------------------------------------
    def _setup_tasks_tab(self) -> None:
        layout = QVBoxLayout(self.tab_tasks)
        layout.setContentsMargins(10, 10, 10, 10)

        # Toolbar
        tb = QHBoxLayout()
        self.task_filter = QComboBox()
        self.task_filter.addItems(["All Statuses", "Pending", "In Progress", "Completed", "Cancelled"])
        self.task_filter.currentTextChanged.connect(self.load_tasks)
        tb.addWidget(QLabel("Filter:"))
        tb.addWidget(self.task_filter)
        tb.addStretch()

        btn_add = QPushButton("+ Add Task")
        btn_add.clicked.connect(self._add_task_dialog)
        btn_complete = QPushButton("Mark Complete")
        btn_complete.clicked.connect(self._mark_task_complete)
        btn_del = QPushButton("Delete Task")
        btn_del.setObjectName("dangerBtn")
        btn_del.clicked.connect(self._delete_task)

        tb.addWidget(btn_add)
        tb.addWidget(btn_complete)
        tb.addWidget(btn_del)
        layout.addLayout(tb)

        self.tasks_table = QTableWidget(0, 5)
        self.tasks_table.setHorizontalHeaderLabels(["ID", "Title", "Status", "Priority", "Due Date"])
        self.tasks_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tasks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tasks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tasks_table)

    def load_tasks(self) -> None:
        if not self.task_manager:
            return
        selected_filter = self.task_filter.currentText()
        st = None
        if selected_filter == "Pending":
            st = TaskStatus.PENDING
        elif selected_filter == "In Progress":
            st = TaskStatus.IN_PROGRESS
        elif selected_filter == "Completed":
            st = TaskStatus.COMPLETED
        elif selected_filter == "Cancelled":
            st = TaskStatus.CANCELLED

        tasks = self.task_manager.list_tasks(status=st)
        self.tasks_table.setRowCount(len(tasks))

        for row, t in enumerate(tasks):
            self.tasks_table.setItem(row, 0, QTableWidgetItem(t.id[:8]))
            self.tasks_table.setItem(row, 1, QTableWidgetItem(t.title))
            self.tasks_table.setItem(row, 2, QTableWidgetItem(t.status.value.upper()))
            self.tasks_table.setItem(row, 3, QTableWidgetItem(f"P{t.priority}"))
            self.tasks_table.setItem(row, 4, QTableWidgetItem(t.due_date or "-"))

    def _add_task_dialog(self) -> None:
        title, ok = QInputDialog.getText(self, "Add Task", "Task Title:")
        if ok and title.strip():
            self.task_manager.create_task(title=title.strip())
            self.load_tasks()

    def _mark_task_complete(self) -> None:
        row = self.tasks_table.currentRow()
        if row < 0:
            return
        task_id = self.tasks_table.item(row, 0).text()
        all_tasks = self.task_manager.list_tasks()
        matched = [t for t in all_tasks if t.id.startswith(task_id)]
        if matched:
            self.task_manager.complete_task(matched[0].id)
            self.load_tasks()

    def _delete_task(self) -> None:
        row = self.tasks_table.currentRow()
        if row < 0:
            return
        task_id = self.tasks_table.item(row, 0).text()
        all_tasks = self.task_manager.list_tasks()
        matched = [t for t in all_tasks if t.id.startswith(task_id)]
        if matched:
            self.task_manager.delete_task(matched[0].id)
            self.load_tasks()

    # -------------------------------------------------------------------------
    # 2. Reminders Tab
    # -------------------------------------------------------------------------
    def _setup_reminders_tab(self) -> None:
        layout = QVBoxLayout(self.tab_reminders)
        layout.setContentsMargins(10, 10, 10, 10)

        tb = QHBoxLayout()
        tb.addStretch()

        btn_add = QPushButton("+ Add Reminder")
        btn_add.clicked.connect(self._add_reminder_dialog)
        btn_snooze = QPushButton("Snooze (+10m)")
        btn_snooze.setObjectName("secondaryBtn")
        btn_snooze.clicked.connect(self._snooze_reminder)
        btn_dismiss = QPushButton("Cancel / Dismiss")
        btn_dismiss.setObjectName("dangerBtn")
        btn_dismiss.clicked.connect(self._cancel_reminder)

        tb.addWidget(btn_add)
        tb.addWidget(btn_snooze)
        tb.addWidget(btn_dismiss)
        layout.addLayout(tb)

        self.reminders_table = QTableWidget(0, 5)
        self.reminders_table.setHorizontalHeaderLabels(["ID", "Title", "Due Time", "Recurrence", "Status"])
        self.reminders_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.reminders_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.reminders_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.reminders_table)

    def load_reminders(self) -> None:
        if not self.reminder_manager:
            return
        reminders = self.reminder_manager.list_reminders()
        self.reminders_table.setRowCount(len(reminders))

        for row, r in enumerate(reminders):
            self.reminders_table.setItem(row, 0, QTableWidgetItem(r.id[:8]))
            self.reminders_table.setItem(row, 1, QTableWidgetItem(r.title))
            self.reminders_table.setItem(row, 2, QTableWidgetItem(r.due_at_local))
            self.reminders_table.setItem(row, 3, QTableWidgetItem(r.recurrence or "-"))
            self.reminders_table.setItem(row, 4, QTableWidgetItem(r.status.value.upper()))

    def _add_reminder_dialog(self) -> None:
        text, ok = QInputDialog.getText(
            self,
            "Add Reminder",
            "Command (e.g. 'Remind me tomorrow at 9 AM to submit report'):",
        )
        if ok and text.strip():
            rem, prompt = self.reminder_manager.create_reminder_from_natural_language(text.strip())
            if prompt:
                QMessageBox.warning(self, "Clarification Needed", prompt)
            self.load_reminders()

    def _snooze_reminder(self) -> None:
        row = self.reminders_table.currentRow()
        if row < 0:
            return
        rem_id = self.reminders_table.item(row, 0).text()
        all_rems = self.reminder_manager.list_reminders()
        matched = [r for r in all_rems if r.id.startswith(rem_id)]
        if matched:
            self.reminder_manager.snooze(matched[0].id, minutes=10)
            self.load_reminders()

    def _cancel_reminder(self) -> None:
        row = self.reminders_table.currentRow()
        if row < 0:
            return
        rem_id = self.reminders_table.item(row, 0).text()
        all_rems = self.reminder_manager.list_reminders()
        matched = [r for r in all_rems if r.id.startswith(rem_id)]
        if matched:
            self.reminder_manager.cancel(matched[0].id)
            self.load_reminders()

    # -------------------------------------------------------------------------
    # 3. Timers Tab
    # -------------------------------------------------------------------------
    def _setup_timers_tab(self) -> None:
        layout = QVBoxLayout(self.tab_timers)
        layout.setContentsMargins(10, 10, 10, 10)

        tb = QHBoxLayout()
        tb.addStretch()

        btn_start = QPushButton("+ Set Timer")
        btn_start.clicked.connect(self._add_timer_dialog)
        btn_pause = QPushButton("Pause / Resume")
        btn_pause.setObjectName("secondaryBtn")
        btn_pause.clicked.connect(self._toggle_timer)
        btn_cancel = QPushButton("Cancel Timer")
        btn_cancel.setObjectName("dangerBtn")
        btn_cancel.clicked.connect(self._cancel_timer)

        tb.addWidget(btn_start)
        tb.addWidget(btn_pause)
        tb.addWidget(btn_cancel)
        layout.addLayout(tb)

        self.timers_table = QTableWidget(0, 5)
        self.timers_table.setHorizontalHeaderLabels(["ID", "Label", "Duration", "Remaining", "Status"])
        self.timers_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.timers_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.timers_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.timers_table)

    def load_timers(self) -> None:
        if not self.timer_manager:
            return
        timers = self.timer_manager.list_active_timers()
        self.timers_table.setRowCount(len(timers))

        for row, t in enumerate(timers):
            rem_str = f"{t.remaining_seconds:.1f}s" if t.remaining_seconds is not None else "-"
            self.timers_table.setItem(row, 0, QTableWidgetItem(t.id[:8]))
            self.timers_table.setItem(row, 1, QTableWidgetItem(t.label))
            self.timers_table.setItem(row, 2, QTableWidgetItem(f"{t.duration_seconds:.0f}s"))
            self.timers_table.setItem(row, 3, QTableWidgetItem(rem_str))
            self.timers_table.setItem(row, 4, QTableWidgetItem(t.status.value.upper()))

    def _add_timer_dialog(self) -> None:
        mins, ok = QInputDialog.getDouble(self, "Set Timer", "Duration in minutes:", 5.0, 0.1, 1440.0, 1)
        if ok and mins > 0:
            label, ok_label = QInputDialog.getText(self, "Timer Label", "Label:", text="Timer")
            lbl = label if ok_label and label.strip() else "Timer"
            self.timer_manager.start_timer(label=lbl, duration_seconds=mins * 60)
            self.load_timers()

    def _toggle_timer(self) -> None:
        row = self.timers_table.currentRow()
        if row < 0:
            return
        tid = self.timers_table.item(row, 0).text()
        timers = self.timer_manager.list_active_timers()
        matched = [t for t in timers if t.id.startswith(tid)]
        if matched:
            t = matched[0]
            if t.status.value == "running":
                self.timer_manager.pause_timer(t.id)
            else:
                self.timer_manager.resume_timer(t.id)
            self.load_timers()

    def _cancel_timer(self) -> None:
        row = self.timers_table.currentRow()
        if row < 0:
            return
        tid = self.timers_table.item(row, 0).text()
        timers = self.timer_manager.list_active_timers()
        matched = [t for t in timers if t.id.startswith(tid)]
        if matched:
            self.timer_manager.cancel_timer(matched[0].id)
            self.load_timers()

    # -------------------------------------------------------------------------
    # 4. Automations Tab
    # -------------------------------------------------------------------------
    def _setup_automations_tab(self) -> None:
        layout = QVBoxLayout(self.tab_automations)
        layout.setContentsMargins(10, 10, 10, 10)

        tb = QHBoxLayout()
        tb.addStretch()

        btn_toggle = QPushButton("Toggle Enable/Disable")
        btn_toggle.setObjectName("secondaryBtn")
        btn_toggle.clicked.connect(self._toggle_automation)
        btn_del = QPushButton("Delete Rule")
        btn_del.setObjectName("dangerBtn")
        btn_del.clicked.connect(self._delete_automation)

        tb.addWidget(btn_toggle)
        tb.addWidget(btn_del)
        layout.addLayout(tb)

        self.auto_table = QTableWidget(0, 5)
        self.auto_table.setHorizontalHeaderLabels(["ID", "Name", "Trigger", "Run Count", "Status"])
        self.auto_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.auto_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.auto_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.auto_table)

    def load_automations(self) -> None:
        if not self.automation_engine:
            return
        rules = self.automation_engine.list_rules()
        self.auto_table.setRowCount(len(rules))

        for row, r in enumerate(rules):
            st = "ENABLED" if r.enabled else "DISABLED"
            self.auto_table.setItem(row, 0, QTableWidgetItem(r.id[:8]))
            self.auto_table.setItem(row, 1, QTableWidgetItem(r.name))
            self.auto_table.setItem(row, 2, QTableWidgetItem(r.trigger_type.value.upper()))
            self.auto_table.setItem(row, 3, QTableWidgetItem(str(r.run_count)))
            self.auto_table.setItem(row, 4, QTableWidgetItem(st))

    def _toggle_automation(self) -> None:
        row = self.auto_table.currentRow()
        if row < 0:
            return
        aid = self.auto_table.item(row, 0).text()
        rules = self.automation_engine.list_rules()
        matched = [r for r in rules if r.id.startswith(aid)]
        if matched:
            r = matched[0]
            self.automation_engine.enable_rule(r.id, not r.enabled)
            self.load_automations()

    def _delete_automation(self) -> None:
        row = self.auto_table.currentRow()
        if row < 0:
            return
        aid = self.auto_table.item(row, 0).text()
        rules = self.automation_engine.list_rules()
        matched = [r for r in rules if r.id.startswith(aid)]
        if matched:
            self.automation_engine.delete_rule(matched[0].id)
            self.load_automations()

    # -------------------------------------------------------------------------
    # 5. Quiet Hours Tab
    # -------------------------------------------------------------------------
    def _setup_quiet_hours_tab(self) -> None:
        layout = QVBoxLayout(self.tab_quiet_hours)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        desc = QLabel(
            "During Quiet Hours / Do Not Disturb, desktop toast notifications and voice speech are silenced.\n"
            "Urgent notifications (such as expiring timers) will override this setting if enabled below."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self.qh_enabled_chk = QCheckBox("Enable Quiet Hours / DND Mode")
        layout.addWidget(self.qh_enabled_chk)

        time_layout = QHBoxLayout()
        time_layout.addWidget(QLabel("Start Time:"))
        self.qh_start_edit = QLineEdit("22:00")
        self.qh_start_edit.setPlaceholderText("HH:MM (e.g. 22:00)")
        time_layout.addWidget(self.qh_start_edit)

        time_layout.addWidget(QLabel("End Time:"))
        self.qh_end_edit = QLineEdit("07:00")
        self.qh_end_edit.setPlaceholderText("HH:MM (e.g. 07:00)")
        time_layout.addWidget(self.qh_end_edit)
        time_layout.addStretch()
        layout.addLayout(time_layout)

        self.qh_urgent_chk = QCheckBox("Allow URGENT alerts to override Quiet Hours")
        self.qh_urgent_chk.setChecked(True)
        layout.addWidget(self.qh_urgent_chk)

        btn_save = QPushButton("Save Quiet Hours Settings")
        btn_save.clicked.connect(self._save_quiet_hours)
        layout.addWidget(btn_save)
        layout.addStretch()

    def load_quiet_hours(self) -> None:
        if not self.notification_service:
            return
        qh = self.notification_service.quiet_hours
        self.qh_enabled_chk.setChecked(qh.enabled)
        self.qh_start_edit.setText(qh.start_time_str)
        self.qh_end_edit.setText(qh.end_time_str)
        self.qh_urgent_chk.setChecked(qh.urgent_override)

    def _save_quiet_hours(self) -> None:
        if not self.notification_service:
            return
        qh = self.notification_service.quiet_hours
        qh.enabled = self.qh_enabled_chk.isChecked()
        qh.set_schedule(self.qh_start_edit.text(), self.qh_end_edit.text(), enabled=qh.enabled)
        qh.urgent_override = self.qh_urgent_chk.isChecked()
        QMessageBox.information(self, "Quiet Hours", "Quiet Hours policy updated successfully.")

    # -------------------------------------------------------------------------
    # Central Loading & Refresh
    # -------------------------------------------------------------------------
    def load_all(self) -> None:
        self.load_tasks()
        self.load_reminders()
        self.load_timers()
        self.load_automations()
        self.load_quiet_hours()

    def _on_timer_tick(self) -> None:
        # Live refresh of timers table if active tab is timers
        if self.tabs.currentIndex() == 2:
            self.load_timers()
