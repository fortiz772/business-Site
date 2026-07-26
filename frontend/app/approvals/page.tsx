"use client";

import { useEffect, useState } from "react";
import { api, ApprovalOut } from "@/lib/api";
import { StatusRegion } from "@/components/StatusRegion";

export default function ApprovalsPage() {
  const [approvals, setApprovals] = useState<ApprovalOut[] | null>(null);
  const [reauth, setReauth] = useState<Record<string, boolean>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [messageIsError, setMessageIsError] = useState(false);

  function load() {
    api.get<ApprovalOut[]>("/approvals?status=PENDING").then(setApprovals).catch(() => setApprovals([]));
  }

  useEffect(load, []);

  async function decide(id: string, approve: boolean) {
    setBusyId(id);
    setMessage(null);
    setMessageIsError(false);
    try {
      await api.post(`/approvals/${id}/decide`, { approve, reauthenticated: !!reauth[id] });
      setMessage(approve ? "Approved." : "Rejected.");
      load();
    } catch (err) {
      setMessageIsError(true);
      setMessage(
        `Could not record your decision${
          String(err).includes("reauthentication") ? " — this is a high-risk action and needs reauthentication first." : "."
        }`
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Approvals</h1>
          <p className="page-subtitle">
            Every consequential parameter is shown verbatim below. Nothing here has been executed yet — deciding is the
            only way anything happens.
          </p>
        </div>
      </div>

      <StatusRegion message={message} tone={messageIsError ? "assertive" : "polite"} />

      <div className="card">
        {!approvals && <div className="empty-state">Loading…</div>}
        {approvals && approvals.length === 0 && <div className="empty-state">Nothing waiting on you.</div>}
        {approvals?.map((a) => (
          <div key={a.id} style={{ borderBottom: "1px solid var(--border)", padding: "16px 0" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div className="list-item-title">{a.action_type.replace(/_/g, " ")}</div>
              <span className="badge badge-approval">{a.risk_level} risk</span>
            </div>
            <div className="list-item-meta">
              Requested by {a.agent_id.replace(/_/g, " ")} · expires {new Date(a.expires_at).toLocaleString()}
            </div>

            <pre
              style={{
                background: "var(--bg-sunken)",
                borderRadius: "var(--radius-sm)",
                padding: 12,
                fontSize: 12,
                overflowX: "auto",
                marginTop: 10,
              }}
            >
              {JSON.stringify(a.payload, null, 2)}
            </pre>

            {a.requires_reauthentication && (
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, marginTop: 8 }}>
                <input
                  type="checkbox"
                  checked={!!reauth[a.id]}
                  onChange={(e) => setReauth((r) => ({ ...r, [a.id]: e.target.checked }))}
                />
                I have reauthenticated and confirm this exact action
              </label>
            )}

            <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
              <button className="btn btn-primary" disabled={busyId === a.id} onClick={() => decide(a.id, true)}>
                Approve
              </button>
              <button className="btn btn-danger" disabled={busyId === a.id} onClick={() => decide(a.id, false)}>
                Reject
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
