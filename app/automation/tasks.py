"""Task Manager handling task lifecycle, priority, overdue detection, and persistence."""

from datetime import datetime, timezone
import threading
from typing import Any, Callable, List, Optional

from app.automation.models import Task, TaskPriority, TaskStatus
from app.database.repositories.tasks import TaskRepository
from app.logging import get_logger

logger = get_logger("automation.tasks")


class TaskManager:
    """Manages assistant tasks, deadlines, status transitions, and queries."""

    def __init__(self, repository: TaskRepository):
        self.repository = repository
        self._listeners: List[Callable[[Task, str], None]] = []
        self._lock = threading.Lock()

    def add_listener(self, listener: Callable[[Task, str], None]) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[Task, str], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def create_task(
        self,
        title: str,
        priority: int = 1,
        due_date: Optional[str] = None,
        description: str = "",
        recurrence: Optional[str] = None,
        source: str = "user",
        metadata: Optional[dict[str, Any]] = None,
    ) -> Task:
        """Create and store a new task."""
        task_id = self.repository.create_task(
            title=title.strip(),
            priority=priority,
            due_date=due_date,
            description=description.strip(),
            recurrence=recurrence,
            source=source,
            metadata=metadata,
        )
        task_dict = self.repository.get_task(task_id)
        task = Task(**task_dict)
        logger.info(f"Task created: '{task.title}' (ID: {task.id}, Priority: {task.priority})", event="task_created")
        self._notify_listeners(task, "created")
        return task

    def get_task(self, task_id: str) -> Optional[Task]:
        task_dict = self.repository.get_task(task_id)
        if not task_dict:
            return None
        return Task(**task_dict)

    def update_task_status(self, task_id: str, status: TaskStatus) -> Optional[Task]:
        """Update task status (e.g. COMPLETED, IN_PROGRESS, CANCELLED)."""
        ok = self.repository.update_task_status(task_id, status.value)
        if not ok:
            return None
        task = self.get_task(task_id)
        if task:
            logger.info(f"Task '{task.title}' status updated to {status.value}", event="task_status_changed")
            self._notify_listeners(task, "status_changed")
        return task

    def complete_task(self, task_id: str) -> Optional[Task]:
        return self.update_task_status(task_id, TaskStatus.COMPLETED)

    def cancel_task(self, task_id: str) -> Optional[Task]:
        return self.update_task_status(task_id, TaskStatus.CANCELLED)

    def delete_task(self, task_id: str) -> bool:
        task = self.get_task(task_id)
        ok = self.repository.delete_task(task_id)
        if ok and task:
            logger.info(f"Task deleted: '{task.title}' (ID: {task.id})", event="task_deleted")
            self._notify_listeners(task, "deleted")
        return ok

    def list_tasks(
        self,
        status: Optional[TaskStatus] = None,
        priority: Optional[int] = None,
        query: Optional[str] = None,
        limit: int = 100,
    ) -> List[Task]:
        raw_list = self.repository.list_tasks(
            status=status.value if status else None,
            priority=priority,
            query=query,
            limit=limit,
        )
        return [Task(**t) for t in raw_list]

    def get_overdue_tasks(self, reference_dt: Optional[datetime] = None) -> List[Task]:
        """Return pending or in_progress tasks where due_date < reference_dt (or now)."""
        now = reference_dt or datetime.now(timezone.utc)
        all_active = self.list_tasks(status=TaskStatus.PENDING) + self.list_tasks(status=TaskStatus.IN_PROGRESS)
        overdue = []
        for t in all_active:
            if t.due_date:
                try:
                    due_dt = datetime.fromisoformat(t.due_date)
                    if due_dt.tzinfo is None:
                        due_dt = due_dt.replace(tzinfo=timezone.utc)
                    if due_dt < now:
                        overdue.append(t)
                except Exception:
                    pass
        return overdue

    def _notify_listeners(self, task: Task, action: str) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(task, action)
            except Exception as e:
                logger.error(f"Error in task listener: {e}", event="listener_error")
