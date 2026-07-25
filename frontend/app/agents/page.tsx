const AGENTS = [
  {
    name: "Portfolio Agent",
    scope: "Read-only portfolio summaries; proposes (never executes) stock trades.",
    connections: ["brokerage (read by default, write only once you enable it)"],
  },
  {
    name: "Email Agent",
    scope: "Reads mail; drafts (never sends without approval) emails to third parties.",
    connections: ["gmail (read by default, write only once you enable it)"],
  },
  {
    name: "App Manager Agent",
    scope: "Plans, builds, and tests software projects; deploys only after a confirmed approval and provider success.",
    connections: ["deployment_provider (write, approval-gated)"],
  },
  {
    name: "Calendar Agent",
    scope: "Reads the agenda and flags conflicts; changes or cancellations require approval.",
    connections: ["calendar (read by default, write only once you enable it)"],
  },
  {
    name: "Business Development Agent",
    scope: "Scans Fiverr, LinkedIn, and Freelancer.com for leads; proposes (never submits without approval) bids/posts.",
    connections: ["fiverr", "linkedin", "freelancer (read by default, write only once you enable it)"],
  },
];

export default function AgentsPage() {
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Agents</h1>
          <p className="page-subtitle">
            Five specialists, each with its own bounded tools and connections. The Chief of Staff coordinates them but
            has none of these connections itself.
          </p>
        </div>
      </div>
      {AGENTS.map((agent) => (
        <div className="card" key={agent.name}>
          <div className="list-item-title" style={{ fontSize: 15 }}>
            {agent.name}
          </div>
          <p style={{ color: "var(--text-secondary)", fontSize: 14, margin: "6px 0" }}>{agent.scope}</p>
          <div style={{ fontSize: 13, color: "var(--text-tertiary)" }}>Connections: {agent.connections.join(", ")}</div>
        </div>
      ))}
    </div>
  );
}
