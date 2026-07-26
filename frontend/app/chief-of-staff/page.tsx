"use client";

import { useState } from "react";
import { api } from "@/lib/api";

interface Turn {
  role: "user" | "assistant";
  text: string;
}

export default function ChiefOfStaffPage() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!message.trim()) return;
    const userTurn: Turn = { role: "user", text: message };
    setTurns((t) => [...t, userTurn]);
    setMessage("");
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ reply: string }>("/chief-of-staff/chat", { message: userTurn.text });
      setTurns((t) => [...t, { role: "assistant", text: res.reply }]);
    } catch (err) {
      setError(
        "The Chief of Staff chat requires OPENAI_API_KEY to be configured on the backend. Everything else in this " +
          "app (Today, Approvals, Notifications, Activity) works without it."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Chief of Staff</h1>
          <p className="page-subtitle">
            Combines status from all five specialists into one answer. It never sends emails, trades stock, deploys
            code, or touches your calendar itself — only a specialist can, and only with your approval.
          </p>
        </div>
      </div>

      <div className="card" style={{ minHeight: 240 }} aria-live="polite" aria-relevant="additions">
        {turns.length === 0 && <div className="empty-state">Ask about your day, e.g. &quot;What needs my approval?&quot;</div>}
        {turns.map((t, i) => (
          <div key={i} className="list-item" style={{ alignItems: "flex-start" }}>
            <div>
              <div className="list-item-meta">{t.role === "user" ? "You" : "Chief of Staff"}</div>
              <div style={{ fontSize: 14, marginTop: 4, whiteSpace: "pre-wrap" }}>{t.text}</div>
            </div>
          </div>
        ))}
        {error && (
          <div role="alert" aria-live="assertive" className="card" style={{ borderColor: "var(--status-blocked)", marginTop: 12 }}>
            {error}
          </div>
        )}
      </div>

      <form onSubmit={send} style={{ display: "flex", gap: 8, marginTop: 16 }}>
        <label htmlFor="cos-message" style={{ position: "absolute", left: -9999 }}>
          Message the Chief of Staff
        </label>
        <input
          id="cos-message"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder="What needs my approval today?"
          style={{
            flex: 1,
            minHeight: 44,
            padding: "0 14px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border)",
            background: "var(--bg-elevated)",
          }}
        />
        <button className="btn btn-primary" type="submit" disabled={busy}>
          Send
        </button>
      </form>
    </div>
  );
}
