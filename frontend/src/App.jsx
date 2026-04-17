import React, { useCallback, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  addEdge,
  useNodesState,
  useEdgesState,
} from "reactflow";

const API = "http://localhost:8000";

const AGENT_TYPES = ["summarizer", "classifier", "extractor", "router", "human_approval"];

let nodeIdCounter = 1;

export default function App() {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [runResult, setRunResult] = useState(null);
  const [initialInput, setInitialInput] = useState(
    '{"text": "This is a sample input to the workflow.", "labels": ["positive","negative"], "routes":["urgent","normal"], "fields":["name","email"]}'
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const onConnect = useCallback(
    (params) => setEdges((eds) => addEdge(params, eds)),
    [setEdges]
  );

  function addNode(type) {
    const id = `n${nodeIdCounter++}`;
    setNodes((ns) => [
      ...ns,
      {
        id,
        type: "default",
        data: { label: `${id}: ${type}`, agentType: type },
        position: { x: 100 + ns.length * 60, y: 100 + ns.length * 40 },
      },
    ]);
  }

  async function runWorkflow() {
    setBusy(true);
    setError("");
    setRunResult(null);
    try {
      const wfBody = {
        name: "canvas-workflow",
        nodes: nodes.map((n) => ({
          id: n.id,
          type: n.data.agentType,
          config: defaultConfig(n.data.agentType),
        })),
        edges: edges.map((e) => ({ source: e.source, target: e.target })),
      };
      const created = await fetch(`${API}/workflows`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(wfBody),
      }).then((r) => r.json());

      const input = JSON.parse(initialInput);
      const run = await fetch(`${API}/workflows/${created.id}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input }),
      }).then((r) => r.json());
      setRunResult(run);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function approveRun(approved) {
    if (!runResult) return;
    const updated = await fetch(`${API}/runs/${runResult.id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    }).then((r) => r.json());
    setRunResult(updated);
  }

  return (
    <div style={{ height: "100vh", display: "flex", flexDirection: "column" }}>
      <header style={styles.header}>
        <h2 style={{ margin: 0 }}>FlowForge</h2>
        <div style={{ display: "flex", gap: 6 }}>
          {AGENT_TYPES.map((t) => (
            <button key={t} onClick={() => addNode(t)} style={styles.btn}>
              + {t}
            </button>
          ))}
          <button onClick={runWorkflow} disabled={busy || nodes.length === 0} style={styles.runBtn}>
            {busy ? "Running..." : "Run"}
          </button>
        </div>
      </header>

      <div style={{ flex: 1, display: "flex" }}>
        <div style={{ flex: 2 }}>
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            fitView
          >
            <Background />
            <Controls />
            <MiniMap />
          </ReactFlow>
        </div>
        <div style={styles.sidebar}>
          <h4>Initial input (JSON)</h4>
          <textarea
            value={initialInput}
            onChange={(e) => setInitialInput(e.target.value)}
            rows={6}
            style={{ width: "100%", fontFamily: "monospace", fontSize: 12 }}
          />

          {error && <div style={styles.error}>{error}</div>}

          {runResult && (
            <>
              <h4>Run status: {runResult.status}</h4>
              {runResult.status === "awaiting_approval" && (
                <div>
                  <p>Pending: {runResult.pending_approval_node}</p>
                  <button onClick={() => approveRun(true)} style={styles.runBtn}>
                    Approve
                  </button>{" "}
                  <button onClick={() => approveRun(false)} style={styles.btn}>
                    Reject
                  </button>
                </div>
              )}
              <h4>Node executions</h4>
              <ol style={{ fontSize: 12 }}>
                {runResult.node_executions.map((ne) => (
                  <li key={ne.node_id}>
                    <strong>{ne.node_id}</strong> ({ne.status})
                    {ne.output && (
                      <pre style={styles.pre}>{JSON.stringify(ne.output, null, 2)}</pre>
                    )}
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function defaultConfig(type) {
  switch (type) {
    case "summarizer":
      return { max_words: 20 };
    case "classifier":
      return { labels: ["positive", "negative"] };
    case "extractor":
      return { fields: ["name", "email"] };
    case "router":
      return { routes: ["urgent", "normal"] };
    default:
      return {};
  }
}

const styles = {
  header: {
    padding: "12px 20px",
    borderBottom: "1px solid #ddd",
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    background: "#fafafa",
  },
  btn: {
    padding: "6px 10px",
    fontSize: 13,
    background: "white",
    border: "1px solid #ccc",
    borderRadius: 4,
    cursor: "pointer",
  },
  runBtn: {
    padding: "6px 14px",
    fontSize: 13,
    background: "#2563eb",
    color: "white",
    border: "none",
    borderRadius: 4,
    cursor: "pointer",
  },
  sidebar: {
    flex: 1,
    padding: 16,
    borderLeft: "1px solid #ddd",
    overflowY: "auto",
    background: "#fafafa",
    fontFamily: "system-ui, sans-serif",
  },
  pre: {
    background: "#fff",
    padding: 6,
    border: "1px solid #eee",
    borderRadius: 4,
    fontSize: 11,
    maxHeight: 150,
    overflow: "auto",
  },
  error: { background: "#fee", color: "#900", padding: 10, borderRadius: 4 },
};
