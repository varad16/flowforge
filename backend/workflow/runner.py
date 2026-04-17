"""Workflow runner — topological execution with routing + human-in-the-loop."""
import time
import uuid
from collections import defaultdict, deque
from typing import Any, Dict, List, Optional, Tuple

from workflow.schemas import (
    Workflow, Node, Edge, Run, NodeExecution,
)
from agents.agents import AGENT_REGISTRY


class WorkflowRunner:
    def __init__(self, mock_mode: bool = True):
        self.mock_mode = mock_mode

    def _topo_order(self, nodes: List[Node], edges: List[Edge]) -> List[str]:
        """Kahn's algorithm. Breaks cycles by raising."""
        indeg = defaultdict(int)
        adj = defaultdict(list)
        for n in nodes:
            indeg[n.id] = indeg.get(n.id, 0)
        for e in edges:
            adj[e.source].append(e.target)
            indeg[e.target] += 1
        q = deque([n.id for n in nodes if indeg[n.id] == 0])
        order = []
        while q:
            nid = q.popleft()
            order.append(nid)
            for nxt in adj[nid]:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    q.append(nxt)
        if len(order) != len(nodes):
            raise ValueError("Workflow contains a cycle")
        return order

    def run(self, wf: Workflow, initial_input: Dict[str, Any]) -> Run:
        """Execute end-to-end. If a human_approval node is reached, returns awaiting_approval."""
        run = Run(
            id=str(uuid.uuid4()),
            workflow_id=wf.id or "inline",
            status="running",
            node_executions=[NodeExecution(node_id=n.id, status="pending") for n in wf.nodes],
        )
        return self._execute(wf, run, initial_input, skip_until=None)

    def resume(self, wf: Workflow, run: Run, approved: bool, approval_payload: Optional[Dict] = None) -> Run:
        if not approved:
            run.status = "failed"
            for ex in run.node_executions:
                if ex.node_id == run.pending_approval_node:
                    ex.status = "failed"
                    ex.error = "human rejected"
            return run
        # Mark approval node complete and continue
        for ex in run.node_executions:
            if ex.node_id == run.pending_approval_node:
                ex.status = "completed"
                ex.output = approval_payload or {"approved": True}
        resume_from = run.pending_approval_node
        run.pending_approval_node = None
        run.status = "running"
        return self._execute(wf, run, run.node_executions[0].input or {}, skip_until=resume_from)

    def _execute(
        self, wf: Workflow, run: Run, initial_input: Dict[str, Any], skip_until: Optional[str]
    ) -> Run:
        order = self._topo_order(wf.nodes, wf.edges)
        nodes_by_id = {n.id: n for n in wf.nodes}
        exec_by_id = {e.node_id: e for e in run.node_executions}
        outputs: Dict[str, Dict[str, Any]] = {
            ex.node_id: ex.output for ex in run.node_executions if ex.output
        }

        # Resume semantics: if skip_until set, start processing nodes that come after it
        if skip_until:
            idx = order.index(skip_until)
            start_idx = idx + 1
        else:
            start_idx = 0

        for nid in order[start_idx:]:
            node = nodes_by_id[nid]
            ex = exec_by_id[nid]

            # Check routing: did an upstream router exclude this path?
            excluded = self._is_excluded_by_router(nid, wf, outputs, exec_by_id)
            if excluded:
                ex.status = "skipped"
                continue

            # Assemble input: start with initial input so common fields (labels,
            # routes, fields, etc.) flow through; overlay predecessor outputs.
            preds = [e.source for e in wf.edges if e.target == nid]
            node_input = dict(initial_input)
            for p in preds:
                if p in outputs and outputs[p]:
                    node_input.update(outputs[p])
            # Convenience remapping so summarizer → downstream composes naturally.
            if preds and "summary" in node_input:
                node_input["text"] = node_input["summary"]

            if node.type == "human_approval":
                ex.status = "running"
                ex.input = node_input
                run.pending_approval_node = nid
                run.status = "awaiting_approval"
                return run

            agent_cls = AGENT_REGISTRY.get(node.type)
            if not agent_cls:
                ex.status = "failed"
                ex.error = f"unknown agent type: {node.type}"
                run.status = "failed"
                return run

            agent = agent_cls(mock_mode=self.mock_mode)
            ex.input = node_input
            ex.status = "running"
            t0 = time.time()
            try:
                out = agent.run(node_input, node.config)
                ex.output = out
                outputs[nid] = out
                ex.status = "completed"
            except Exception as e:
                ex.status = "failed"
                ex.error = str(e)
                run.status = "failed"
                return run
            ex.duration_ms = int((time.time() - t0) * 1000)

        run.status = "completed"
        # final output = output of last topologically-ordered completed node
        for nid in reversed(order):
            ex = exec_by_id[nid]
            if ex.status == "completed" and ex.output:
                run.final_output = ex.output
                break
        return run

    def _is_excluded_by_router(
        self,
        node_id: str,
        wf: Workflow,
        outputs: Dict[str, Dict],
        exec_by_id: Dict[str, NodeExecution],
    ) -> bool:
        """If any predecessor is a router whose `next` output doesn't match our edge condition, skip."""
        for e in wf.edges:
            if e.target != node_id:
                continue
            src_node = next((n for n in wf.nodes if n.id == e.source), None)
            if not src_node or src_node.type != "router":
                continue
            if e.source not in outputs:
                continue
            router_next = outputs[e.source].get("next")
            # Edge's condition must match the router's `next`. If the edge has no condition, it's a default path.
            if e.condition is not None and e.condition != router_next:
                return True
        return False
