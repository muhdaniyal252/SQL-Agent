import React, { useEffect, useState } from "react";
import CodeEditor from "@uiw/react-textarea-code-editor";
import ResultsGrid from "./ResultsGrid.jsx";
import ChartVisualization from "./ChartVisualization.jsx";

export default function ResultsPanel({ current, onRunSql, onTeach, running }) {
  const [tab, setTab] = useState("results");
  const [sql, setSql] = useState("");
  const [taught, setTaught] = useState(false);

  useEffect(() => {
    setSql(current?.sql || "");
    setTaught(false);
    // When a query is awaiting approval, jump to the SQL tab.
    if (current?.pending_approval) setTab("sql");
    else if (current?.data) setTab("results");
  }, [current]);

  if (!current) {
    return (
      <div className="results-panel empty">
        <div className="placeholder">
          <h2>Results appear here</h2>
          <p className="subtle">
            Ask a question in the chat. The generated SQL, a data grid, and an
            auto-selected chart will show up in this panel.
          </p>
        </div>
      </div>
    );
  }

  const { data, chart, pending_approval, schema_mode, examples_used } = current;

  return (
    <div className="results-panel">
      <div className="tabs">
        <button className={tab === "results" ? "active" : ""} onClick={() => setTab("results")} disabled={!data}>
          Results
        </button>
        <button className={tab === "chart" ? "active" : ""} onClick={() => setTab("chart")} disabled={!data}>
          Chart
        </button>
        <button className={tab === "sql" ? "active" : ""} onClick={() => setTab("sql")}>
          SQL
        </button>
        <div className="tabs-meta subtle">
          {schema_mode && <span>schema: {schema_mode}</span>}
          {typeof examples_used === "number" && examples_used > 0 && (
            <span> · {examples_used} example(s)</span>
          )}
        </div>
      </div>

      {pending_approval && (
        <div className="approval-banner">
          Review the SQL below, edit if needed, then run it.
        </div>
      )}

      <div className="tab-body">
        {tab === "results" && data && <ResultsGrid data={data} />}
        {tab === "chart" && data && <ChartVisualization chart={chart} data={data} />}
        {tab === "sql" && (
          <div className="sql-editor">
            <CodeEditor
              value={sql}
              language="sql"
              placeholder="SELECT ..."
              onChange={(e) => setSql(e.target.value)}
              padding={14}
              data-color-mode="dark"
              style={{
                fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                fontSize: 13,
                background: "#11151c",
                borderRadius: 8,
                minHeight: 180,
              }}
            />
            <div className="sql-actions">
              <button className="primary" onClick={() => onRunSql(sql)} disabled={running}>
                {running ? "Running…" : "Run SQL"}
              </button>
              <button
                className="ghost"
                disabled={taught || !data}
                onClick={async () => {
                  await onTeach(sql);
                  setTaught(true);
                }}
                title="Save this question→SQL as a verified example"
              >
                {taught ? "✓ Taught" : "Teach Agent"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
