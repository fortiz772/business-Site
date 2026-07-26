"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { usePlaidLink } from "react-plaid-link";
import { api, API_BASE_URL, ConnectionOut } from "@/lib/api";

const CONNECT_OPTIONS = [
  { provider: "gmail", agentId: "email_agent", label: "Gmail", kind: "google" as const },
  { provider: "calendar", agentId: "calendar_agent", label: "Calendar", kind: "google" as const },
  { provider: "plaid", agentId: "portfolio_agent", label: "Investments (Plaid)", kind: "plaid" as const },
  { provider: "linkedin", agentId: "business_development_agent", label: "LinkedIn", kind: "generic" as const },
  { provider: "freelancer", agentId: "business_development_agent", label: "Freelancer", kind: "generic" as const },
];

function PlaidConnectButton({ onDone }: { onDone: () => void }) {
  const [linkToken, setLinkToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    try {
      const res = await api.post<{ link_token: string }>("/connections/plaid/link-token");
      setLinkToken(res.link_token);
    } catch (err) {
      setError(
        "Plaid isn't configured yet on the backend (needs ACC_PLAID_ENABLED + your own Plaid client_id/secret — see README 'Connecting Plaid')."
      );
    }
  }

  return (
    <>
      <button className="btn btn-primary" onClick={start}>
        Connect Investments (Plaid)
      </button>
      {error && <div style={{ color: "var(--status-failed)", fontSize: 13, marginTop: 6 }}>{error}</div>}
      {linkToken && <PlaidLinkLauncher linkToken={linkToken} onDone={onDone} />}
    </>
  );
}

function PlaidLinkLauncher({ linkToken, onDone }: { linkToken: string; onDone: () => void }) {
  const { open, ready } = usePlaidLink({
    token: linkToken,
    onSuccess: async (public_token) => {
      await api.post("/connections/plaid/exchange", { public_token });
      onDone();
    },
  });

  useEffect(() => {
    if (ready) open();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready]);

  return null;
}

export default function ConnectionsPage() {
  return (
    <Suspense fallback={<div className="card">Loading…</div>}>
      <ConnectionsPageInner />
    </Suspense>
  );
}

function ConnectionsPageInner() {
  const [connections, setConnections] = useState<ConnectionOut[] | null>(null);
  const searchParams = useSearchParams();
  const connected = searchParams.get("connected");
  const error = searchParams.get("error");

  function load() {
    api.get<ConnectionOut[]>("/connections").then(setConnections).catch(() => setConnections([]));
  }

  useEffect(load, []);

  async function act(id: string, action: "pause" | "reauthorize" | "revoke") {
    await api.post(`/connections/${id}/${action}`);
    load();
  }

  const connectedProviders = new Set((connections || []).map((c) => c.provider));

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

      {connected && (
        <div className="card" style={{ marginBottom: 16 }}>
          Connected {connected.replace(/_/g, " ")}.
        </div>
      )}
      {error && (
        <div className="card" style={{ marginBottom: 16, borderColor: "var(--status-failed)" }}>
          Couldn&apos;t connect: {error}
        </div>
      )}

      <h2 className="section-title">Connect a provider</h2>
      <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {CONNECT_OPTIONS.map((opt) =>
          connectedProviders.has(opt.provider) ? null : opt.kind === "google" ? (
            <a
              key={opt.provider}
              className="btn btn-primary"
              href={`${API_BASE_URL}/connections/google/authorize?agent_id=${opt.agentId}`}
            >
              Connect {opt.label}
            </a>
          ) : opt.kind === "generic" ? (
            <a key={opt.provider} className="btn btn-primary" href={`${API_BASE_URL}/connections/${opt.provider}/authorize`}>
              Connect {opt.label}
            </a>
          ) : (
            <PlaidConnectButton key={opt.provider} onDone={load} />
          )
        )}
        {CONNECT_OPTIONS.every((opt) => connectedProviders.has(opt.provider)) && (
          <span className="empty-state">Everything above is connected.</span>
        )}
      </div>

      <h2 className="section-title">Your connections</h2>
      <div className="card">
        {connections && connections.length === 0 && <div className="empty-state">No connections yet.</div>}
        {connections?.map((c) => (
          <div key={c.id} style={{ borderBottom: "1px solid var(--border)", padding: "14px 0" }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <div className="list-item-title">
                {c.provider}
                {c.external_account_label ? ` — ${c.external_account_label}` : ""}
              </div>
              <span className="badge badge-running">{c.status}</span>
            </div>
            <div className="list-item-meta">Owned by {c.owner_agent_id.replace(/_/g, " ")}</div>
            <div className="list-item-meta">Read: {c.read_scopes.join(", ") || "none"}</div>
            <div className="list-item-meta">
              Write: {c.write_enabled ? c.write_scopes.join(", ") || "enabled" : "disabled"}
            </div>
            <div className="list-item-meta">
              {c.is_real_connection ? "Real connection" : "Not yet connected to a real account"}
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
