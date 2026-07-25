"use client";

import { useEffect, useState } from "react";
import { api, ConnectionOut } from "@/lib/api";

export default function ConnectionsPage() {
  const [connections, setConnections] = useState<ConnectionOut[] | null>(null);

  function load() {
    api.get<ConnectionOut[]>("/connections").then(setConnections).catch(() => setConnections([]));
  }

  useEffect(load, []);

  async function act(id: string, action: "pause" | "reauthorize" | "revoke") {
    await api.post(`/connections/${id}/${action}`);
    load();
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Connections</h1>
          <p className="page-subtitle">
            Least-privilege by default: read access on, write access off until you explicitly grant it, and standing
            authority expires on its own.
          </p>
        </div>
      </div>

      <div className="card">
        {connections && connections.length === 0 && <div className="empty-state">No connections yet.</div>}
        {connections?.map((c) => (
          <div key={c.id} style={{ borderBottom: "1px solid var(--border)", padding: "14px 0" }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <div className="list-item-title">{c.provider}</div>
              <span className="badge badge-running">{c.status}</span>
            </div>
            <div className="list-item-meta">Owned by {c.owner_agent_id.replace(/_/g, " ")}</div>
            <div className="list-item-meta">Read: {c.read_scopes.join(", ") || "none"}</div>
            <div className="list-item-meta">
              Write: {c.write_enabled ? c.write_scopes.join(", ") || "enabled" : "disabled"}
            </div>
            <div className="list-item-meta">
              Last used: {c.last_used_at ? new Date(c.last_used_at).toLocaleString() : "never"}
            </div>
            {c.standing_authority_expires_at && (
              <div className="list-item-meta">
                Standing authority expires {new Date(c.standing_authority_expires_at).toLocaleDateString()}
              </div>
            )}
            <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
              <button className="btn" onClick={() => act(c.id, "pause")}>
                Pause
              </button>
              <button className="btn" onClick={() => act(c.id, "reauthorize")}>
                Reauthorize
              </button>
              <button className="btn btn-danger" onClick={() => act(c.id, "revoke")}>
                Revoke
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
