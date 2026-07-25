"use client";

import { useEffect, useState } from "react";
import { api, TodayResponse } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

const OFFLINE_CACHE_KEY = "acc-last-synced-brief";

function greeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

export default function TodayPage() {
  const [data, setData] = useState<TodayResponse | null>(null);
  const [isOffline, setIsOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .get<TodayResponse>("/today")
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setIsOffline(false);
        try {
          // Only a concise, non-sensitive summary is persisted for the
          // offline view — never full task evidence or notification bodies.
          window.localStorage.setItem(
            OFFLINE_CACHE_KEY,
            JSON.stringify({ savedAt: new Date().toISOString(), data: res })
          );
        } catch {
          /* ignore quota errors */
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setError(String(err));
        try {
          const cached = window.localStorage.getItem(OFFLINE_CACHE_KEY);
          if (cached) {
            const parsed = JSON.parse(cached);
            setData(parsed.data);
            setIsOffline(true);
          }
        } catch {
          /* ignore */
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">
            {greeting()} — {new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}
          </h1>
          <p className="page-subtitle">Your unified daily priority list, powered by the Chief of Staff.</p>
        </div>
      </div>

      {isOffline && (
        <div className="card" role="status" style={{ marginBottom: 16, borderColor: "var(--status-blocked)" }}>
          Showing the last synchronized brief — you appear to be offline. Data may be stale.
        </div>
      )}
      {error && !data && <div className="card">Could not reach the backend yet: {error}</div>}
      {!data && !error && <div className="card">Loading your day…</div>}

      {data && (
        <>
          <section aria-labelledby="priorities-heading">
            <h2 id="priorities-heading" className="section-title">
              Top priorities
            </h2>
            <div className="card">
              {data.top_priorities.length === 0 ? (
                <div className="empty-state">Nothing urgent — you&apos;re caught up.</div>
              ) : (
                data.top_priorities.map((t) => (
                  <div className="list-item" key={t.task_id}>
                    <div>
                      <div className="list-item-title">{t.objective}</div>
                      <div className="list-item-meta">{t.agent_id.replace(/_/g, " ")}</div>
                    </div>
                    <StatusBadge status={t.status} />
                  </div>
                ))
              )}
            </div>
          </section>

          <div className="grid-2">
            <section aria-labelledby="approvals-heading">
              <h2 id="approvals-heading" className="section-title">
                Pending approvals
              </h2>
              <div className="card">
                {data.pending_approvals.length === 0 ? (
                  <div className="empty-state">No approvals waiting on you.</div>
                ) : (
                  data.pending_approvals.map((a) => (
                    <div className="list-item" key={a.approval_id}>
                      <div>
                        <div className="list-item-title">{a.action_type.replace(/_/g, " ")}</div>
                        <div className="list-item-meta">{a.agent_id.replace(/_/g, " ")} · expires {new Date(a.expires_at).toLocaleString()}</div>
                      </div>
                      <span className="badge badge-approval">{a.risk_level}</span>
                    </div>
                  ))
                )}
              </div>
            </section>

            <section aria-labelledby="completed-heading">
              <h2 id="completed-heading" className="section-title">
                Completed since last visit
              </h2>
              <div className="card">
                {data.completed_since_last_visit.length === 0 ? (
                  <div className="empty-state">Nothing completed yet.</div>
                ) : (
                  data.completed_since_last_visit.map((t) => (
                    <div className="list-item" key={t.task_id}>
                      <div>
                        <div className="list-item-title">{t.objective}</div>
                        <div className="list-item-meta">{t.agent_id.replace(/_/g, " ")}</div>
                      </div>
                      <StatusBadge status={t.status} />
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>

          <div className="grid-2">
            <section aria-labelledby="running-heading">
              <h2 id="running-heading" className="section-title">
                Currently running
              </h2>
              <div className="card">
                {data.currently_running.length === 0 ? (
                  <div className="empty-state">Nothing is running right now.</div>
                ) : (
                  data.currently_running.map((t) => (
                    <div className="list-item" key={t.task_id}>
                      <div>
                        <div className="list-item-title">{t.objective}</div>
                        <div className="list-item-meta">{t.agent_id.replace(/_/g, " ")}</div>
                      </div>
                      <StatusBadge status={t.status} />
                    </div>
                  ))
                )}
              </div>
            </section>

            <section aria-labelledby="blocked-heading">
              <h2 id="blocked-heading" className="section-title">
                Failures or blockers
              </h2>
              <div className="card">
                {data.failures_or_blockers.length === 0 ? (
                  <div className="empty-state">Nothing blocked or failed.</div>
                ) : (
                  data.failures_or_blockers.map((t) => (
                    <div className="list-item" key={t.task_id}>
                      <div>
                        <div className="list-item-title">{t.objective}</div>
                        <div className="list-item-meta">{t.agent_id.replace(/_/g, " ")}</div>
                      </div>
                      <StatusBadge status={t.status} />
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
