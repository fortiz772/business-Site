"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

interface ActivityEvent {
  trace_id: string;
  agent_id: string;
  task_id: string | null;
  stage: string;
  outcome: string;
  at: string;
}

export default function ActivityPage() {
  const [events, setEvents] = useState<ActivityEvent[] | null>(null);

  useEffect(() => {
    api.get<{ events: ActivityEvent[] }>("/activity").then((r) => setEvents(r.events)).catch(() => setEvents([]));
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Activity</h1>
          <p className="page-subtitle">A real-time timeline of verified progress events — no hidden reasoning, just what happened.</p>
        </div>
      </div>

      <div className="card">
        {events && events.length === 0 && <div className="empty-state">No activity yet.</div>}
        {events?.map((e, i) => (
          <div className="list-item" key={`${e.trace_id}-${i}`}>
            <div>
              <div className="list-item-title">{e.stage}</div>
              <div className="list-item-meta">{e.agent_id.replace(/_/g, " ")}</div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div style={{ fontSize: 12, color: e.outcome === "DENIED" ? "var(--status-failed)" : "var(--text-tertiary)" }}>
                {e.outcome}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-tertiary)" }}>{new Date(e.at).toLocaleTimeString()}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
