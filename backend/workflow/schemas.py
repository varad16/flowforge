"""Structured schemas for agent I/O and workflow definitions."""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# ---------- Workflow definitions ----------

NodeType = Literal["summarizer", "classifier", "extractor", "router", "human_approval"]


class Node(BaseModel):
    id: str
    type: NodeType
    config: Dict[str, Any] = {}


class Edge(BaseModel):
    source: str
    target: str
    # For router-typed sources, `condition` matches the router's `next` output.
    condition: Optional[str] = None


class Workflow(BaseModel):
    id: Optional[str] = None
    name: str
    nodes: List[Node]
    edges: List[Edge]


# ---------- Agent I/O ----------

class SummarizerInput(BaseModel):
    text: str
    max_words: int = 50


class SummarizerOutput(BaseModel):
    summary: str
    word_count: int


class ClassifierInput(BaseModel):
    text: str
    labels: List[str]


class ClassifierOutput(BaseModel):
    label: str
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractorInput(BaseModel):
    text: str
    fields: List[str]


class ExtractorOutput(BaseModel):
    extracted: Dict[str, str]


class RouterInput(BaseModel):
    text: str
    routes: List[str]


class RouterOutput(BaseModel):
    next: str
    reason: str


# ---------- Execution state ----------

RunStatus = Literal["pending", "running", "awaiting_approval", "completed", "failed"]


class NodeExecution(BaseModel):
    node_id: str
    status: Literal["pending", "running", "completed", "failed", "skipped"]
    input: Optional[Dict[str, Any]] = None
    output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    duration_ms: Optional[int] = None


class Run(BaseModel):
    id: str
    workflow_id: str
    status: RunStatus
    node_executions: List[NodeExecution]
    pending_approval_node: Optional[str] = None
    final_output: Optional[Dict[str, Any]] = None
