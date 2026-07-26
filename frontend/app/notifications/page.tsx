"use client";

import { useEffect, useState } from "react";
import { api, InboxItem } from "@/lib/api";
import { SeverityTag } from "@/components/StatusBadge";
import { StatusRegion } from "@/components/StatusRegion";

interface DeliveryRow {
  delivery_id: string;
  event_title: string;
  channel: string;
  delivery_status: string;
  retry_count: number;
  last_error: string | null;
  is_test: boolean;
}

export default function NotificationsPage() {
  const [inbox, setInbox] = useState<InboxItem[] | null>(null);
  const [deliveries, setDeliveries] = useState<DeliveryRow[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  function load() {
    api.get<InboxItem[]>("/notifications/inbox").then(setInbox).catch(() => setInbox([]));
    api.get<DeliveryRow[]>("/notifications/deliveries").then(setDeliveries).catch(() => setDeliveries([]));
  }

  useEffect(load, []);

  async function retry(id: string) {
    await api.post(`/notifications/deliveries/${id}/retry`);
    setMessage("Retry queued.");
    load();
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Notifications</h1>
          <p className="page-subtitle">Your in-app inbox and delivery history across every channel.</p>
        </div>
      </div>

      <StatusRegion message={message} />

      <h2 className="section-title">Inbox</h2>
      <div className="card">
        {inbox && inbox.length === 0 && <div className="empty-state">Nothing yet.</div>}
        {inbox?.map((item) => (
          <div className="list-item" key={item.event_id}>
            <div>
              <div className="list-item-title">{item.title}</div>
              <div className="list-item-meta">{item.short_summary}</div>
              <SeverityTag severity={item.severity} />
            </div>
            <span style={{ fontSize: 12, color: "var(--text-tertiary)" }}>
              {new Date(item.created_at).toLocaleString()}
            </span>
          </div>
        ))}
      </div>

      <h2 className="section-title">Delivery history</h2>
      <div className="card">
        {deliveries && deliveries.length === 0 && <div className="empty-state">No deliveries yet.</div>}
        {deliveries?.map((d) => (
          <div className="list-item" key={d.delivery_id}>
            <div>
              <div className="list-item-title">
                {d.event_title} {d.is_test && <span style={{ color: "var(--severity-action)" }}>[TEST]</span>}
              </div>
              <div className="list-item-meta">
                {d.channel} · {d.delivery_status}
                {d.retry_count > 0 ? ` · ${d.retry_count} retr${d.retry_count === 1 ? "y" : "ies"}` : ""}
                {d.last_error ? ` · ${d.last_error}` : ""}
              </div>
            </div>
            {(d.delivery_status === "DEAD_LETTER" || d.delivery_status === "FAILED") && (
              <button className="btn" onClick={() => retry(d.delivery_id)}>
                Retry
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
