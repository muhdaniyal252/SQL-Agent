import React, { useEffect, useRef, useState } from "react";

const EXAMPLE_PROMPTS = [
  "Show total revenue by month for the last year",
  "Top 10 customers by total spend",
  "How many orders were placed each week?",
  "Average order value by product category",
];

export default function ChatPanel({ messages, onAsk, busy }) {
  const [input, setInput] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const send = (text) => {
    const q = (text ?? input).trim();
    if (!q || busy) return;
    onAsk(q);
    setInput("");
  };

  return (
    <div className="chat-panel">
      <div className="chat-header">Conversation</div>

      <div className="chat-scroll">
        {messages.length === 0 && (
          <div className="examples">
            <p className="subtle">Try one of these:</p>
            {EXAMPLE_PROMPTS.map((p) => (
              <button key={p} className="example-prompt" onClick={() => send(p)}>
                {p}
              </button>
            ))}
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.role === "assistant" ? (
              <>
                {m.explanation && <div className="bubble-text">{m.explanation}</div>}
                {m.meta && <div className="bubble-meta">{m.meta}</div>}
                {m.error && <div className="bubble-error">{m.error}</div>}
              </>
            ) : (
              <div className="bubble-text">{m.text}</div>
            )}
          </div>
        ))}

        {busy && <div className="bubble assistant typing">Thinking…</div>}
        <div ref={endRef} />
      </div>

      <form
        className="chat-input"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          rows={2}
          placeholder="Ask a question about your data…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
        />
        <button type="submit" className="primary" disabled={busy || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
