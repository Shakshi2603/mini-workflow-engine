from mini_workflow_engine import AttemptStatus, Task, TaskStatus, Workflow


def test_task_succeeds_after_retry() -> None:
    calls = 0

    def flaky() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary failure")
        return "ok"

    result = Workflow([Task(id="flaky", action=flaky, retries=1)]).run()

    assert calls == 2
    assert result.succeeded is True
    assert result.for_task("flaky").status is TaskStatus.SUCCEEDED
    assert result.for_task("flaky").attempts == 2
    assert [record.status for record in result.attempts] == [
        AttemptStatus.FAILED,
        AttemptStatus.SUCCEEDED,
    ]


def test_dependent_task_waits_for_retrying_parent_to_succeed() -> None:
    events: list[str] = []
    calls = 0

    def parent() -> str:
        nonlocal calls
        calls += 1
        events.append(f"parent#{calls}")
        if calls == 1:
            raise RuntimeError("temporary failure")
        return "parent-ok"

    def child() -> None:
        events.append("child#1")

    result = Workflow(
        [
            Task(id="parent", action=parent, retries=1),
            Task(id="child", action=child, dependencies=("parent",)),
        ]
    ).run()

    assert events == ["parent#1", "parent#2", "child#1"]
    assert calls == 2
    assert result.succeeded is True
    assert result.for_task("parent").status is TaskStatus.SUCCEEDED
    assert result.for_task("parent").attempts == 2
    assert result.for_task("child").status is TaskStatus.SUCCEEDED
    assert result.for_task("child").attempts == 1
    assert result.execution_order == ("parent#1", "parent#2", "child#1")
    assert [record.task_id for record in result.attempts] == ["parent", "parent", "child"]
    assert [record.status for record in result.attempts] == [
        AttemptStatus.FAILED,
        AttemptStatus.SUCCEEDED,
        AttemptStatus.SUCCEEDED,
    ]


def test_permanent_failure_is_reported() -> None:
    def broken() -> None:
        raise ValueError("bad input")

    result = Workflow([Task(id="broken", action=broken, retries=1)]).run()

    task_result = result.for_task("broken")
    assert result.succeeded is False
    assert task_result.status is TaskStatus.FAILED
    assert task_result.attempts == 2
    assert task_result.error == "ValueError: bad input"


def test_dependent_task_is_skipped_after_permanent_failure() -> None:
    events: list[str] = []

    def broken() -> None:
        events.append("broken")
        raise RuntimeError("still broken")

    def downstream() -> None:
        events.append("downstream")

    result = Workflow(
        [
            Task(id="broken", action=broken),
            Task(id="downstream", action=downstream, dependencies=("broken",)),
        ]
    ).run()

    assert events == ["broken"]
    assert result.for_task("broken").status is TaskStatus.FAILED
    assert result.for_task("downstream").status is TaskStatus.SKIPPED
    assert result.for_task("downstream").attempts == 0


def test_skips_propagate_through_dependency_chain() -> None:
    def broken() -> None:
        raise RuntimeError("nope")

    result = Workflow(
        [
            Task(id="root", action=broken),
            Task(id="middle", action=lambda: None, dependencies=("root",)),
            Task(id="leaf", action=lambda: None, dependencies=("middle",)),
        ]
    ).run()

    assert result.for_task("root").status is TaskStatus.FAILED
    assert result.for_task("middle").status is TaskStatus.SKIPPED
    assert result.for_task("leaf").status is TaskStatus.SKIPPED
