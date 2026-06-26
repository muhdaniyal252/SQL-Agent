import React, { useState } from "react";

export default function SchemaBrowser({ session, onSync, syncing, onDisconnect }) {
  const [open, setOpen] = useState(null);
  const { dialect, schema_mode, tables } = session;

  return (
    <aside className="sidebar">
      <div className="sidebar-head">
        <div className="status-dot" title="Connected" />
        <div className="conn-meta">
          <strong>{dialect}</strong>
          <span className="subtle">
            {tables.length} tables · {schema_mode === "rag" ? "Schema RAG" : "full schema"}
          </span>
        </div>
      </div>

      <div className="sidebar-actions">
        <button onClick={onSync} disabled={syncing}>
          {syncing ? "Syncing…" : "Sync Schema"}
        </button>
        <button className="ghost" onClick={onDisconnect}>
          Disconnect
        </button>
      </div>

      <div className="schema-list">
        {tables.map((t) => (
          <div key={t.name} className="schema-table">
            <button className="table-name" onClick={() => setOpen(open === t.name ? null : t.name)}>
              <span>{open === t.name ? "▾" : "▸"}</span> {t.name}
              <span className="col-count">{t.columns.length}</span>
            </button>
            {open === t.name && (
              <ul className="col-list">
                {t.columns.map((c) => (
                  <li key={c.name}>
                    <span className={c.primary_key ? "pk" : ""}>{c.name}</span>
                    <span className="col-type">{c.type}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </aside>
  );
}
