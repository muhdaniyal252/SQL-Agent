import React, { useState } from "react";
import { api } from "./api.js";
import ConnectionModal from "./components/ConnectionModal.jsx";
import SchemaBrowser from "./components/SchemaBrowser.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import ResultsPanel from "./components/ResultsPanel.jsx";

function newConversationId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID();
  return `conv-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
}

export default function App() {
  const [session, setSession] = useState(null); // { session_id, dialect, tables, ... }
  const [conversationId, setConversationId] = useState(null);
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState("");

  const [messages, setMessages] = useState([]);
  const [current, setCurrent] = useState(null); // latest query result for the big panel
  const [lastQuestion, setLastQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [syncing, setSyncing] = useState(false);

  const handleConnect = async (payload) => {
    setConnecting(true);
    setConnectError("");
    try {
      const res = await api.connect(payload);
      setSession(res);
      setConversationId(newConversationId());
      setMessages([]);
      setCurrent(null);
    } catch (e) {
      setConnectError(e.message);
    } finally {
      setConnecting(false);
    }
  };

  const handleDisconnect = async () => {
    if (session) await api.disconnect(session.session_id).catch(() => {});
    setSession(null);
    setMessages([]);
    setCurrent(null);
  };

  const handleAsk = async (question) => {
    setBusy(true);
    setLastQuestion(question);
    setMessages((m) => [...m, { role: "user", text: question }]);
    try {
      const res = await api.query({
        session_id: session.session_id,
        question,
        conversation_id: conversationId,
      });
      setCurrent(res);
      const meta = res.pending_approval
        ? "Awaiting your approval — review the SQL and click Run."
        : res.data
        ? `${res.data.row_count} rows${res.sql_cached ? " · query reused (live data)" : ""}`
        : "";
      setMessages((m) => [
        ...m,
        { role: "assistant", explanation: res.explanation, meta },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", error: e.message }]);
    } finally {
      setBusy(false);
    }
  };

  const handleRunSql = async (sql) => {
    setRunning(true);
    try {
      const res = await api.execute({
        session_id: session.session_id,
        sql,
        question: lastQuestion,
        conversation_id: conversationId,
      });
      setCurrent((c) => ({
        ...c,
        sql: res.sql,
        data: res.data,
        pending_approval: false,
      }));
      setMessages((m) => [
        ...m,
        { role: "assistant", meta: `${res.data.row_count} rows` },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", error: e.message }]);
    } finally {
      setRunning(false);
    }
  };

  const handleTeach = async (sql) => {
    if (!lastQuestion) return;
    try {
      await api.teach({ session_id: session.session_id, question: lastQuestion, sql });
      setMessages((m) => [
        ...m,
        { role: "assistant", meta: "✓ Saved as a verified example for this database." },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", error: e.message }]);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await api.sync({ session_id: session.session_id });
      setSession((s) => ({ ...s, tables: res.tables, table_count: res.table_count }));
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", error: e.message }]);
    } finally {
      setSyncing(false);
    }
  };

  if (!session) {
    return (
      <ConnectionModal onConnect={handleConnect} connecting={connecting} error={connectError} />
    );
  }

  return (
    <div className="app">
      <SchemaBrowser
        session={session}
        onSync={handleSync}
        syncing={syncing}
        onDisconnect={handleDisconnect}
      />
      <main className="results-area">
        <ResultsPanel
          current={current}
          onRunSql={handleRunSql}
          onTeach={handleTeach}
          running={running}
        />
      </main>
      <ChatPanel messages={messages} onAsk={handleAsk} busy={busy} />
    </div>
  );
}
