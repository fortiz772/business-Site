"use client";

/** A visible status/error message that's also announced to screen readers
 * via aria-live, so async action results (approved, verified, failed…)
 * aren't sighted-only feedback. `tone="assertive"` (role="alert") for
 * errors that need immediate attention; `tone="polite"` (role="status",
 * the default) for routine confirmations that can wait for a pause. */
export function StatusRegion({
  message,
  tone = "polite",
  style,
}: {
  message: string | null | undefined;
  tone?: "polite" | "assertive";
  style?: React.CSSProperties;
}) {
  if (!message) return null;
  return (
    <div
      className="card"
      style={{ marginBottom: 16, ...style }}
      role={tone === "assertive" ? "alert" : "status"}
      aria-live={tone}
    >
      {message}
    </div>
  );
}
