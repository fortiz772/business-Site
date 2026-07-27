export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, text || res.statusText);
  }
  if (res.status === 204) return undefined as unknown as T;
  return (await res.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body ? JSON.stringify(body) : undefined }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: body ? JSON.stringify(body) : undefined }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

// ---- Types matching the backend schemas -----------------------------------------------------

export interface TaskSummary {
  task_id: string;
  agent_id: string;
  objective: string;
  status: string;
  summary: string;
  dashboard_url: string;
}

export interface TodayResponse {
  top_priorities: TaskSummary[];
  pending_approvals: { approval_id: string; agent_id: string; action_type: string; risk_level: string; expires_at: string }[];
  completed_since_last_visit: TaskSummary[];
  currently_running: TaskSummary[];
  failures_or_blockers: TaskSummary[];
}

export interface ApprovalOut {
  id: string;
  agent_id: string;
  task_id: string | null;
  action_type: string;
  risk_level: string;
  payload: Record<string, unknown>;
  status: string;
  requires_reauthentication: boolean;
  created_at: string;
  expires_at: string;
}

export interface InboxItem {
  event_id: string;
  event_type: string;
  severity: string;
  title: string;
  short_summary: string;
  dashboard_url: string;
  created_at: string;
  delivery_status: string;
}

export interface ConnectionOut {
  id: string;
  provider: string;
  owner_agent_id: string;
  status: string;
  read_scopes: string[];
  write_scopes: string[];
  write_enabled: boolean;
  always_allow: boolean;
  external_account_label: string | null;
  is_real_connection: boolean;
  last_used_at: string | null;
  last_successful_sync_at: string | null;
  token_expires_at: string | null;
  standing_authority_expires_at: string | null;
}

export interface NotificationSettingsOut {
  timezone: string;
  quiet_hours_start: string;
  quiet_hours_end: string;
  sms_enabled: boolean;
  allow_sensitive_email_content: boolean;
  max_sms_per_day: number;
  max_email_per_day: number;
  min_severity_for_immediate: string;
  morning_brief_time: string;
  evening_brief_time: string;
  weekly_review_day_time: string;
  all_notifications_paused: boolean;
  paused_channels: string[];
}

export interface DestinationOut {
  id: string;
  destination_type: string;
  display_hint: string;
  status: string;
  is_paused: boolean;
}

export interface PortfolioHolding {
  account_name: string | null;
  ticker: string | null;
  security_name: string | null;
  quantity: number;
  institution_value: number | null;
  institution_price: number | null;
}

export interface PortfolioSummary {
  connected: boolean;
  holdings: PortfolioHolding[];
  total_value_usd?: number;
  source?: string;
  as_of?: string;
  message?: string;
}

export interface ProposeTradeResult {
  status: string;
  approval_id: string;
  dashboard_url: string;
  payload: {
    ticker: string;
    side: string;
    quantity: number;
    order_type: string;
    limit_price: number | null;
  };
}
