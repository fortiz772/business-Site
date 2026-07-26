"use client";

import { useEffect, useState } from "react";
import { api, DestinationOut, NotificationSettingsOut } from "@/lib/api";
import { StatusRegion } from "@/components/StatusRegion";

export default function SettingsPage() {
  const [settings, setSettings] = useState<NotificationSettingsOut | null>(null);
  const [destinations, setDestinations] = useState<DestinationOut[] | null>(null);
  const [newDestType, setNewDestType] = useState<"EMAIL" | "SMS">("EMAIL");
  const [newDestValue, setNewDestValue] = useState("");
  const [pendingVerifyId, setPendingVerifyId] = useState<string | null>(null);
  const [verifyCode, setVerifyCode] = useState("");
  const [devCode, setDevCode] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [twilioStatus, setTwilioStatus] = useState<{ ok: boolean; detail: string } | null>(null);

  async function verifyTwilio() {
    setTwilioStatus(null);
    try {
      const report = await api.post<{ account_status: string; from_number: string }>("/connections/twilio/verify");
      setTwilioStatus({ ok: true, detail: `Verified — account ${report.account_status}, sending from ${report.from_number}.` });
    } catch (err) {
      setTwilioStatus({ ok: false, detail: String(err) });
    }
  }

  function load() {
    api.get<NotificationSettingsOut>("/notifications/settings").then(setSettings);
    api.get<DestinationOut[]>("/notifications/destinations").then(setDestinations).catch(() => setDestinations([]));
  }

  useEffect(load, []);

  async function saveSetting<K extends keyof NotificationSettingsOut>(key: K, value: NotificationSettingsOut[K]) {
    const updated = await api.put<NotificationSettingsOut>("/notifications/settings", { [key]: value });
    setSettings(updated);
  }

  async function addDestination(e: React.FormEvent) {
    e.preventDefault();
    const res = await api.post<{ destination_id: string; dev_only_code?: string }>("/notifications/destinations", {
      destination_type: newDestType,
      value: newDestValue,
    });
    setNewDestValue("");
    setPendingVerifyId(res.destination_id);
    setDevCode(res.dev_only_code || null);
    load();
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    if (!pendingVerifyId) return;
    await api.post(`/notifications/destinations/${pendingVerifyId}/verify`, { code: verifyCode });
    setPendingVerifyId(null);
    setVerifyCode("");
    setDevCode(null);
    setMessage("Destination verified.");
    load();
  }

  async function sendTest(destinationId: string, channel: "EMAIL" | "SMS") {
    await api.post("/notifications/test", { destination_id: destinationId, channel });
    setMessage(`Test ${channel.toLowerCase()} sent — check Notifications > Delivery history.`);
  }

  async function revoke(id: string) {
    await api.post(`/notifications/destinations/${id}/revoke`);
    setMessage("Destination revoked.");
    load();
  }

  async function del(id: string) {
    await api.del(`/notifications/destinations/${id}`);
    setMessage("Destination deleted.");
    load();
  }

  if (!settings) return <div className="card">Loading…</div>;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">Notification destinations, quiet hours, digests, and limits.</p>
        </div>
      </div>

      <StatusRegion message={message} />

      <h2 className="section-title">Destinations</h2>
      <div className="card">
        {destinations?.map((d) => (
          <div className="list-item" key={d.id}>
            <div>
              <div className="list-item-title">
                {d.destination_type} · {d.display_hint}
              </div>
              <div className="list-item-meta">{d.status}</div>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              {d.status === "VERIFIED" && (
                <button className="btn" onClick={() => sendTest(d.id, d.destination_type as "EMAIL" | "SMS")}>
                  Send test
                </button>
              )}
              {d.status === "VERIFIED" && (
                <button className="btn btn-danger" onClick={() => revoke(d.id)}>
                  Revoke
                </button>
              )}
              <button className="btn btn-danger" onClick={() => del(d.id)}>
                Delete
              </button>
            </div>
          </div>
        ))}

        <form onSubmit={addDestination} style={{ display: "flex", gap: 8, marginTop: 12 }}>
          <select
            value={newDestType}
            onChange={(e) => setNewDestType(e.target.value as "EMAIL" | "SMS")}
            style={{ minHeight: 44, borderRadius: "var(--radius-sm)", border: "1px solid var(--border)" }}
          >
            <option value="EMAIL">Email</option>
            <option value="SMS">SMS</option>
          </select>
          <input
            aria-label="New destination value"
            value={newDestValue}
            onChange={(e) => setNewDestValue(e.target.value)}
            placeholder={newDestType === "EMAIL" ? "you@example.com" : "+1 555 555 5555"}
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
            Add
          </button>
        </form>

        {pendingVerifyId && (
          <form onSubmit={verify} style={{ display: "flex", gap: 8, marginTop: 12 }}>
            <input
              aria-label="Verification code"
              value={verifyCode}
              onChange={(e) => setVerifyCode(e.target.value)}
              placeholder={devCode ? `Dev code: ${devCode}` : "Enter the code we sent you"}
              style={{
                flex: 1,
                minHeight: 44,
                padding: "0 14px",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border)",
              }}
            />
            <button className="btn btn-primary" type="submit">
              Verify
            </button>
          </form>
        )}
      </div>

      <h2 className="section-title">Quiet hours &amp; timezone</h2>
      <div className="card grid-2">
        <label>
          Timezone
          <input
            defaultValue={settings.timezone}
            onBlur={(e) => saveSetting("timezone", e.target.value)}
            style={{ display: "block", width: "100%", minHeight: 44, marginTop: 4, borderRadius: "var(--radius-sm)", border: "1px solid var(--border)", padding: "0 10px" }}
          />
        </label>
        <label>
          Quiet hours start
          <input
            type="time"
            defaultValue={settings.quiet_hours_start}
            onBlur={(e) => saveSetting("quiet_hours_start", e.target.value)}
            style={{ display: "block", width: "100%", minHeight: 44, marginTop: 4, borderRadius: "var(--radius-sm)", border: "1px solid var(--border)" }}
          />
        </label>
        <label>
          Quiet hours end
          <input
            type="time"
            defaultValue={settings.quiet_hours_end}
            onBlur={(e) => saveSetting("quiet_hours_end", e.target.value)}
            style={{ display: "block", width: "100%", minHeight: 44, marginTop: 4, borderRadius: "var(--radius-sm)", border: "1px solid var(--border)" }}
          />
        </label>
        <label>
          Morning brief time
          <input
            type="time"
            defaultValue={settings.morning_brief_time}
            onBlur={(e) => saveSetting("morning_brief_time", e.target.value)}
            style={{ display: "block", width: "100%", minHeight: 44, marginTop: 4, borderRadius: "var(--radius-sm)", border: "1px solid var(--border)" }}
          />
        </label>
      </div>

      <h2 className="section-title">SMS &amp; limits</h2>
      <div className="card">
        <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <input
            type="checkbox"
            checked={settings.sms_enabled}
            onChange={(e) => saveSetting("sms_enabled", e.target.checked)}
          />
          Enable SMS (disabled by default)
        </label>
        <label style={{ display: "block", marginTop: 12 }}>
          Maximum SMS per day
          <input
            type="number"
            defaultValue={settings.max_sms_per_day}
            onBlur={(e) => saveSetting("max_sms_per_day", Number(e.target.value))}
            style={{ display: "block", width: 120, minHeight: 44, marginTop: 4, borderRadius: "var(--radius-sm)", border: "1px solid var(--border)", padding: "0 10px" }}
          />
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 12 }}>
          <input
            type="checkbox"
            checked={settings.allow_sensitive_email_content}
            onChange={(e) => saveSetting("allow_sensitive_email_content", e.target.checked)}
          />
          Allow sensitive content in email notifications
        </label>
        <div style={{ marginTop: 12 }}>
          <button className="btn" onClick={verifyTwilio}>
            Verify Twilio credentials
          </button>
          {twilioStatus && (
            <div
              role={twilioStatus.ok ? "status" : "alert"}
              aria-live={twilioStatus.ok ? "polite" : "assertive"}
              style={{ fontSize: 13, marginTop: 6, color: twilioStatus.ok ? "var(--status-completed)" : "var(--status-failed)" }}
            >
              {twilioStatus.detail}
            </div>
          )}
        </div>
      </div>

      <h2 className="section-title">Pause</h2>
      <div className="card" style={{ display: "flex", gap: 8 }}>
        <button
          className="btn btn-danger"
          onClick={() => saveSetting("all_notifications_paused", !settings.all_notifications_paused)}
        >
          {settings.all_notifications_paused ? "Resume all notifications" : "Pause all notifications"}
        </button>
      </div>
    </div>
  );
}
