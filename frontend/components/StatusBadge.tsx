const STATUS_LABELS: Record<string, { label: string; className: string }> = {
  QUEUED: { label: "Queued", className: "badge-running" },
  PLANNING: { label: "Planning", className: "badge-running" },
  IN_PROGRESS: { label: "In progress", className: "badge-running" },
  WAITING_FOR_TOOL: { label: "Waiting for tool", className: "badge-running" },
  WAITING_FOR_APPROVAL: { label: "Needs approval", className: "badge-approval" },
  BLOCKED: { label: "Blocked", className: "badge-blocked" },
  PARTIALLY_COMPLETED: { label: "Partially completed", className: "badge-blocked" },
  COMPLETED: { label: "Completed", className: "badge-completed" },
  FAILED: { label: "Failed", className: "badge-failed" },
  CANCELED: { label: "Canceled", className: "badge-blocked" },
};

export function StatusBadge({ status }: { status: string }) {
  const meta = STATUS_LABELS[status] || { label: status, className: "badge-running" };
  // Never rely on color alone: the label text always carries the meaning too.
  return <span className={`badge ${meta.className}`}>{meta.label}</span>;
}

const SEVERITY_COLORS: Record<string, string> = {
  INFO: "var(--severity-info)",
  NOTICE: "var(--severity-notice)",
  ACTION_REQUIRED: "var(--severity-action)",
  URGENT: "var(--severity-urgent)",
  SECURITY: "var(--severity-security)",
};

export function SeverityTag({ severity }: { severity: string }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", fontSize: 12, fontWeight: 600, color: SEVERITY_COLORS[severity] }}>
      <span className="severity-dot" style={{ background: SEVERITY_COLORS[severity] }} />
      {severity.replace("_", " ")}
    </span>
  );
}
