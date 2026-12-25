from types import SimpleNamespace

import pytest

from app.execution.models.execution_state import ExecutionState
from app.execution.models.task_result import TaskResult
from app.execution.models.execution_result import ExecutionResult


class FakeTaskGraph:
    """Minimal graph implementation for isolated state tests."""

    def __init__(self, dependencies=None):
        self.tasks = [
            SimpleNamespace(id=task_id)
            for task_id in (dependencies or {})
        ]
        self.dependencies = dependencies or {}

    def __iter__(self):
        return iter(self.tasks)

    def get_dependencies(self, task_id):
        return self.dependencies.get(task_id, set())


def make_result(task_id, success=True, error=None, output=None):
    return TaskResult(
        task_id=task_id,
        success=success,
        execution_id="execution-test",
        trace_id="trace-test",
        output=output,
        error=error,
        metadata={},
    )


def make_state(dependencies=None):
    graph = FakeTaskGraph(dependencies if dependencies is not None else {
        "task_a": set(),
        "task_b": {"task_a"},
    })

    state = ExecutionState(execution_id="execution-test")
    state.initialize(graph)

    return state


def test_initialize_registers_all_tasks_as_pending():
    state = make_state()

    assert state.status == "RUNNING"
    assert state.pending_tasks == {"task_a", "task_b"}
    assert state.running_tasks == set()
    assert state.completed_tasks == set()
    assert state.failed_tasks == set()
    assert state.blocked_tasks == set()
    assert state.total_tasks == 2
    assert state.executed_tasks == 0


def test_dependencies_require_successful_completion():
    state = make_state()

    assert state.dependencies_satisfied("task_a")
    assert not state.dependencies_satisfied("task_b")

    state.mark_running("task_a")
    state.mark_completed(
        "task_a",
        make_result("task_a", success=True),
    )

    assert state.dependencies_satisfied("task_b")


def test_failed_dependency_is_not_satisfied():
    state = make_state()

    state.mark_running("task_a")
    state.mark_failed(
        "task_a",
        make_result(
            "task_a",
            success=False,
            error="Agent execution failed",
        ),
    )

    assert not state.dependencies_satisfied("task_b")
    assert state.dependencies_failed("task_b")
    assert "task_a" in state.failed_tasks


def test_blocked_task_is_distinct_from_failed_task():
    state = make_state()

    result = make_result(
        "task_b",
        success=False,
        error="Dependency failed",
    )

    state.mark_blocked("task_b", result)

    assert "task_b" in state.blocked_tasks
    assert "task_b" not in state.failed_tasks
    assert "task_b" not in state.completed_tasks
    assert state.task_results["task_b"] is result


def test_successful_completion_updates_state_consistently():
    state = make_state()

    state.mark_running("task_a")

    result = make_result(
        "task_a",
        success=True,
        output={"value": 123},
    )

    state.mark_completed("task_a", result)

    assert "task_a" in state.completed_tasks
    assert "task_a" not in state.running_tasks
    assert "task_a" not in state.pending_tasks
    assert state.task_results["task_a"] is result
    assert state.executed_tasks == 1


def test_failed_completion_updates_state_consistently():
    state = make_state()

    state.mark_running("task_a")

    result = make_result(
        "task_a",
        success=False,
        error="Execution failed",
    )

    state.mark_failed("task_a", result)

    assert "task_a" in state.failed_tasks
    assert "task_a" not in state.running_tasks
    assert "task_a" not in state.pending_tasks
    assert state.task_results["task_a"] is result


def test_progress_stays_within_valid_range():
    state = make_state()

    assert state.progress == 0.0

    state.mark_running("task_a")
    assert 0.0 <= state.progress <= 1.0

    state.mark_completed(
        "task_a",
        make_result("task_a"),
    )

    assert state.progress == 0.5

    state.mark_running("task_b")
    state.mark_completed(
        "task_b",
        make_result("task_b"),
    )

    assert state.progress == 1.0
    assert state.all_finished()
    assert state.all_successful()


def test_execution_result_counts_are_consistent():
    results = [
        make_result("task_a", success=True),
        make_result(
            "task_b",
            success=False,
            error="Task failed",
        ),
    ]

    execution = ExecutionResult(
        success=False,
        task_results=results,
    )

    assert execution.completed_tasks == 1
    assert execution.failed_tasks == 1
    assert execution.has_errors() is False

    execution.add_result(
        make_result(
            "task_c",
            success=False,
            error="Another failure",
        )
    )

    assert execution.failed_tasks == 2
    assert execution.has_errors()
    assert len(execution.errors) == 1


def test_execution_result_serializes_task_results():
    result = make_result(
        "task_a",
        success=True,
        output={"answer": 42},
    )

    execution = ExecutionResult(
        success=True,
        task_results=[result],
        execution_time=1.25,
        metadata={"total_tasks": 1},
    )

    serialized = execution.to_dict()

    assert serialized["success"] is True
    assert serialized["completed_tasks"] == 1
    assert serialized["failed_tasks"] == 0
    assert serialized["execution_time"] == 1.25
    assert serialized["task_results"][0]["task_id"] == "task_a"
    assert serialized["task_results"][0]["output"] == {"answer": 42}


def test_empty_execution_has_zero_progress():
    state = make_state({})

    assert state.total_tasks == 0
    assert state.executed_tasks == 0
    assert state.progress == 0.0
    assert state.all_finished()
    assert state.all_successful()

