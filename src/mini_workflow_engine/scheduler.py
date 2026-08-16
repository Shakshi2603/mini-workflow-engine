"""Deterministic task scheduling decisions."""

from __future__ import annotations

from collections.abc import Mapping

from .models import Task, TaskStatus


class Scheduler:
    """Choose the next task based on dependencies and execution state.

    Fresh tasks are preferred over retries. Within each group, task IDs are
    sorted so that a workflow has a stable execution order across runs.
    """

    _TERMINAL = frozenset(
        {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.SKIPPED}
    )

    def __init__(self, tasks: Mapping[str, Task]) -> None:
        self._tasks = dict(tasks)

    def terminal(self, states: Mapping[str, TaskStatus]) -> bool:
        return all(state in self._TERMINAL for state in states.values())

    def tasks_to_skip(self, states: Mapping[str, TaskStatus]) -> tuple[str, ...]:
        """Return pending tasks blocked by terminal dependency failures."""

        skipped: list[str] = []
        for task_id in sorted(self._tasks):
            if states[task_id] is not TaskStatus.PENDING:
                continue
            dependency_states = (
                states[dependency_id]
                for dependency_id in self._tasks[task_id].dependencies
            )
            if any(
                state in {TaskStatus.FAILED, TaskStatus.SKIPPED}
                for state in dependency_states
            ):
                skipped.append(task_id)
        return tuple(skipped)

    def next_task(self, states: Mapping[str, TaskStatus]) -> str | None:
        """Return the next runnable task ID, or ``None`` when none is ready."""

        fresh = [
            task_id
            for task_id in sorted(self._tasks)
            if states[task_id] is TaskStatus.PENDING
            and self._dependencies_satisfied(task_id, states)
        ]
        if fresh:
            return fresh[0]

        retries = [
            task_id
            for task_id in sorted(self._tasks)
            if states[task_id] is TaskStatus.RETRY_PENDING
        ]
        return retries[0] if retries else None

    def _dependencies_satisfied(
        self,
        task_id: str,
        states: Mapping[str, TaskStatus],
    ) -> bool:
        dependencies = self._tasks[task_id].dependencies
        return all(
            states[dependency_id] is TaskStatus.SUCCEEDED
            for dependency_id in dependencies
        )
