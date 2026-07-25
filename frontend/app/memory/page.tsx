"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

interface RuleOut {
  id: string;
  description: string;
  status: string;
  proposed_rule: Record<string, unknown>;
}

export default function MemoryPage() {
  const [rules, setRules] = useState<RuleOut[] | null>(null);
  const [feedback, setFeedback] = useState("");

  function load() {
    api.get<RuleOut[]>("/notifications/preferences").then(setRules).catch(() => setRules([]));
  }

  useEffect(load, []);

  async function propose(e: React.FormEvent) {
    e.preventDefault();
    if (!feedback.trim()) return;
    await api.post("/notifications/preferences/propose", { feedback_text: feedback });
    setFeedback("");
    load();
  }

  async function confirm(id: string) {
    await api.post(`/notifications/preferences/${id}/confirm`, {});
    load();
  }

  async function setStatus(id: string, status: string) {
    await api.patch(`/notifications/preferences/${id}`, { status });
    load();
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Memory</h1>
          <p className="page-subtitle">
            Notification preferences learned from your feedback. Nothing here activates until you confirm it —
            opening or ignoring a message is never treated as consent.
          </p>
        </div>
      </div>

      <form onSubmit={propose} style={{ display: "flex", gap: 8, marginBottom: 20 }}>
        <input
          aria-label="Notification feedback"
          value={feedback}
          onChange={(e) => setFeedback(e.target.value)}
          placeholder={'e.g. "Don\'t text me about successful tests"'}
          style={{
            flex: 1,
            minHeight: 44,
            padding: "0 14px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border)",
            background: "var(--bg-elevated)",
          }}
        />
        <button className="btn btn-primary" type="submit">
          Propose rule
        </button>
      </form>

      <div className="card">
        {rules && rules.length === 0 && <div className="empty-state">No learned rules yet.</div>}
        {rules?.map((r) => (
          <div className="list-item" key={r.id}>
            <div>
              <div className="list-item-title">{r.description}</div>
              <div className="list-item-meta">{r.status}</div>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              {r.status === "PROPOSED" && (
                <button className="btn btn-primary" onClick={() => confirm(r.id)}>
                  Confirm
                </button>
              )}
              {r.status === "ACTIVE" && (
                <button className="btn" onClick={() => setStatus(r.id, "PAUSED")}>
                  Pause
                </button>
              )}
              {r.status === "PAUSED" && (
                <button className="btn" onClick={() => setStatus(r.id, "ACTIVE")}>
                  Resume
                </button>
              )}
              <button className="btn btn-danger" onClick={() => setStatus(r.id, "DELETED")}>
                Delete
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
