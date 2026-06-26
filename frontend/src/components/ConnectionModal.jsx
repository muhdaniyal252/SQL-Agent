import React, { useState } from "react";

const PROVIDERS = {
  gemini: ["gemini-1.5-flash", "gemini-1.5-pro", "gemini-2.0-flash"],
  openai: ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
  anthropic: ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022"],
};

const SAMPLES = [
  { label: "sample: small (10 tables)", value: "sqlite:////app/data/small.db" },
  { label: "sample: large (100 tables)", value: "sqlite:////app/data/large.db" },
  { label: "postgres", value: "postgresql+psycopg2://user:pass@host:5432/dbname" },
  { label: "mysql", value: "mysql+pymysql://user:pass@host:3306/dbname" },
];

export default function ConnectionModal({ onConnect, connecting, error }) {
  const [connectionString, setConnectionString] = useState("");
  const [provider, setProvider] = useState("openai");
  const [model, setModel] = useState(PROVIDERS.openai[0]);
  const [approvalGate, setApprovalGate] = useState(false);

  const submit = (e) => {
    e.preventDefault();
    onConnect({
      connection_string: connectionString.trim(),
      provider,
      model,
      approval_gate: approvalGate,
    });
  };

  return (
    <div className="modal-overlay">
      <form className="modal" onSubmit={submit}>
        <h1>SQL Agent</h1>
        <p className="subtle">
          Connect a database to start asking questions in plain English.
        </p>

        <label>Database connection string</label>
        <input
          type="text"
          placeholder="postgresql+psycopg2://user:pass@host:5432/db"
          value={connectionString}
          onChange={(e) => setConnectionString(e.target.value)}
          autoFocus
        />
        <div className="samples">
          {SAMPLES.map((s) => (
            <button type="button" key={s.value} className="chip" onClick={() => setConnectionString(s.value)}>
              {s.label}
            </button>
          ))}
        </div>

        <div className="row">
          <div className="col">
            <label>LLM Provider</label>
            <select
              value={provider}
              onChange={(e) => {
                setProvider(e.target.value);
                setModel(PROVIDERS[e.target.value][0]);
              }}
            >
              {Object.keys(PROVIDERS).map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
          <div className="col">
            <label>Model</label>
            <select value={model} onChange={(e) => setModel(e.target.value)}>
              {PROVIDERS[provider].map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        </div>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={approvalGate}
            onChange={(e) => setApprovalGate(e.target.checked)}
          />
          Review SQL before running (approval gate)
        </label>

        {error && <div className="error-box">{error}</div>}

        <button type="submit" className="primary" disabled={connecting || !connectionString.trim()}>
          {connecting ? "Connecting…" : "Connect"}
        </button>
        <p className="hint">
          Credentials are encrypted server-side and never returned to the browser.
        </p>
      </form>
    </div>
  );
}
