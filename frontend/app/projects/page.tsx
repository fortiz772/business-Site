"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

interface TaskOut {
  task_id: string;
  agent_id: string;
  requested_objective: string;
  status: string;
  concise_summary: string;
  dashboard_url: string;
  remaining_work: string[];
}

export default function ProjectsPage() {
  const [tasks, setTasks] = useState<TaskOut[] | null>(null);

  useEffect(() => {
    api.get<TaskOut[]>("/tasks").then(setTasks).catch(() => setTasks([]));
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Projects</h1>
          <p className="page-subtitle">Every task, with its deterministic status — never a free-form claim.</p>
        </div>
      </div>

      <div className="card">
        {!tasks && <div className="empty-state">Loading…</div>}
        {tasks && tasks.length === 0 && <div className="empty-state">No tasks yet.</div>}
        {tasks?.map((t) => (
          <div className="list-item" key={t.task_id}>
            <div>
              <div className="list-item-title">{t.requested_objective}</div>
              <div className="list-item-meta">
                {t.agent_id.replace(/_/g, " ")} {t.concise_summary ? `· ${t.concise_summary}` : ""}
              </div>
              {t.remaining_work.length > 0 && (
                <div className="list-item-meta">Remaining: {t.remaining_work.join(", ")}</div>
              )}
            </div>
            <StatusBadge status={t.status} />
          </div>
        ))}
      </div>
    </div>
  );
}
