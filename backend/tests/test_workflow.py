"""Tests for FlowForge workflow engine."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from workflow.schemas import Workflow, Node, Edge
from workflow.runner import WorkflowRunner


def test_simple_linear_workflow():
    wf = Workflow(
        name="linear",
        nodes=[
            Node(id="sum", type="summarizer", config={"max_words": 5}),
        ],
        edges=[],
    )
    runner = WorkflowRunner(mock_mode=True)
    run = runner.run(wf, {"text": "This is a fairly long input text that should be summarized down"})
    assert run.status == "completed"
    assert run.node_executions[0].output["summary"].startswith("This is a fairly long")


def test_two_node_handoff():
    wf = Workflow(
        name="handoff",
        nodes=[
            Node(id="sum", type="summarizer", config={"max_words": 4}),
            Node(id="clf", type="classifier", config={"labels": ["short", "long"]}),
        ],
        edges=[Edge(source="sum", target="clf")],
    )
    runner = WorkflowRunner(mock_mode=True)
    run = runner.run(wf, {"text": "Hello world this is an example input"})
    assert run.status == "completed"
    clf_exec = next(e for e in run.node_executions if e.node_id == "clf")
    assert clf_exec.output["label"] in {"short", "long"}


def test_router_excludes_branch():
    wf = Workflow(
        name="routed",
        nodes=[
            Node(id="r", type="router", config={"routes": ["urgent", "normal"]}),
            Node(id="a", type="summarizer", config={"max_words": 3}),
            Node(id="b", type="summarizer", config={"max_words": 100}),
        ],
        edges=[
            Edge(source="r", target="a", condition="urgent"),
            Edge(source="r", target="b", condition="normal"),
        ],
    )
    runner = WorkflowRunner(mock_mode=True)
    run = runner.run(wf, {"text": "This urgent message needs fast handling", "routes": ["urgent", "normal"]})
    assert run.status == "completed"
    # One of a/b should be skipped
    statuses = {e.node_id: e.status for e in run.node_executions}
    assert "skipped" in statuses.values()


def test_human_approval_pauses():
    wf = Workflow(
        name="with_approval",
        nodes=[
            Node(id="sum", type="summarizer", config={"max_words": 5}),
            Node(id="approval", type="human_approval"),
            Node(id="clf", type="classifier", config={"labels": ["a", "b"]}),
        ],
        edges=[
            Edge(source="sum", target="approval"),
            Edge(source="approval", target="clf"),
        ],
    )
    runner = WorkflowRunner(mock_mode=True)
    run = runner.run(wf, {"text": "needs human review"})
    assert run.status == "awaiting_approval"
    assert run.pending_approval_node == "approval"

    run2 = runner.resume(wf, run, approved=True)
    assert run2.status == "completed"
    clf_exec = next(e for e in run2.node_executions if e.node_id == "clf")
    assert clf_exec.status == "completed"


def test_cycle_detection():
    wf = Workflow(
        name="cycle",
        nodes=[
            Node(id="a", type="summarizer"),
            Node(id="b", type="summarizer"),
        ],
        edges=[Edge(source="a", target="b"), Edge(source="b", target="a")],
    )
    runner = WorkflowRunner(mock_mode=True)
    import pytest
    with pytest.raises(ValueError):
        runner.run(wf, {"text": "test"})


def test_extractor_agent():
    wf = Workflow(
        name="extract",
        nodes=[Node(id="ex", type="extractor", config={"fields": ["name", "email"]})],
        edges=[],
    )
    runner = WorkflowRunner(mock_mode=True)
    run = runner.run(wf, {"text": "name: Alice\nemail: alice@example.com"})
    assert run.status == "completed"
    extracted = run.node_executions[0].output["extracted"]
    assert extracted["name"] == "Alice"
