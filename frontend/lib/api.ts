const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000/api/v1";

export type Meeting = {
  id: string;
  title: string;
  status: string;
  created_at?: string;
};

export type MeetingDetail = Meeting & {
  transcript_text: string | null;
  transcript_segments: { speaker: string; start: number; end: number; text: string }[] | null;
  executive_summary: string | null;
  intelligence: {
    decisions: string[];
    action_items: { description: string; owner: string | null; due_date: string | null }[];
    risks: string[];
    deadlines: string[];
    open_questions: string[];
    sentiment: string | null;
    // One entry per AI agent that failed for this meeting (the pipeline still
    // finishes as "completed", just with that agent's section empty).
    agent_errors?: { agent: string; error: string }[];
    github_issues?: { action_item_index: number; issue_number: number; issue_url: string }[];
    jira_issues?: { action_item_index: number; issue_key: string; issue_url: string }[];
  } | null;
  failure_reason: string | null;
};

export type OrgUser = {
  id: string;
  email: string;
  full_name: string;
  role: "owner" | "admin" | "member";
  organization_id: string;
};

export type AuditLogEntry = {
  id: string;
  action: string;
  detail: string | null;
  actor_user_id: string | null;
};

export type AnalyticsOverview = {
  period_days: number;
  total_meetings: number;
  meetings_by_status: Record<string, number>;
  completed_meetings: number;
  total_decisions: number;
  total_action_items: number;
  total_risks_raised: number;
  recurring_risks: string[];
  sentiment_breakdown: Record<string, number>;
  meeting_frequency_by_week: Record<string, number>;
  not_yet_available: string[];
};

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem("access_token");
}

export function setToken(token: string): void {
  window.sessionStorage.setItem("access_token", token);
}

export function clearToken(): void {
  window.sessionStorage.removeItem("access_token");
}

export function isSignedIn(): boolean {
  return getToken() !== null;
}

// The backend runs on Render's free tier, which spins the service down
// after ~15 minutes idle and takes 30-50+ seconds to wake back up on the
// next request. During that wake-up window a request can stall long
// enough that the browser gives up on the connection and `fetch` throws
// a generic network TypeError ("Failed to fetch") -- even though the
// backend is still alive and finishes the request anyway a few seconds
// later (which is why a retry, or even just reloading the page, often
// shows the thing that "failed" actually succeeded). Retrying automatically
// a couple of times with backoff smooths over exactly that cold-start
// window instead of surfacing a scary, misleading error to the user on
// the very first request after any idle period.
const COLD_START_RETRY_DELAYS_MS = [2000, 5000, 10000];

async function fetchWithColdStartRetry(
  input: RequestInfo | URL,
  init: RequestInit
): Promise<Response> {
  let lastError: unknown;
  for (let attempt = 0; attempt <= COLD_START_RETRY_DELAYS_MS.length; attempt++) {
    try {
      return await fetch(input, init);
    } catch (err) {
      // A thrown error here means the request never got a response at all
      // (network error / connection reset / stalled during cold start) --
      // as opposed to the server responding with a non-2xx status, which
      // does NOT throw and is handled separately below. Only this
      // "never got a response" case is safe to blindly retry.
      lastError = err;
      if (attempt < COLD_START_RETRY_DELAYS_MS.length) {
        await new Promise((resolve) => setTimeout(resolve, COLD_START_RETRY_DELAYS_MS[attempt]));
      }
    }
  }
  throw lastError;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);

  // Only GETs are retried: re-sending a POST/PATCH whose first attempt
  // reached the server (but whose response was lost) would repeat its side
  // effect -- duplicate GitHub/Jira issues, duplicate accounts.
  const isReadOnly = !options.method || options.method.toUpperCase() === "GET";
  const doFetch = isReadOnly ? fetchWithColdStartRetry : fetch;
  const response = await doFetch(`${API_BASE_URL}${path}`, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail || `Request failed: ${response.status}`);
  }
  return response.json();
}

export async function login(email: string, password: string) {
  const form = new URLSearchParams();
  form.set("username", email);
  form.set("password", password);
  return request<{ access_token: string; refresh_token: string }>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: form.toString(),
  });
}

export async function getOAuthLoginUrl(provider: "google" | "microsoft"): Promise<string> {
  const { authorization_url } = await request<{ authorization_url: string }>(
    `/auth/oauth/${provider}/login`
  );
  return authorization_url;
}

export async function register(payload: {
  email: string;
  password: string;
  full_name: string;
  organization_name: string;
}) {
  return request("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function getCurrentUser(): Promise<OrgUser> {
  return request<OrgUser>("/auth/me");
}

export async function listMeetings(): Promise<Meeting[]> {
  return request<Meeting[]>("/meetings");
}

export async function getMeeting(id: string): Promise<MeetingDetail> {
  return request<MeetingDetail>(`/meetings/${id}`);
}

export type DeleteMeetingResult = {
  id: string;
  audio_deleted: boolean;
  // false when the cross-meeting search index couldn't be cleaned (the
  // meeting itself is deleted regardless).
  search_index_cleaned: boolean;
};

// Permanently deletes a meeting: audio file, transcript, analysis and its
// search-index entries. Not retried automatically (it is not a GET).
export async function deleteMeeting(id: string): Promise<DeleteMeetingResult> {
  return request<DeleteMeetingResult>(`/meetings/${id}`, { method: "DELETE" });
}

// Re-runs the AI analysis (summary, decisions, action items, risks) and
// search indexing on an already-transcribed meeting. Not retried automatically.
export async function reprocessMeeting(id: string): Promise<Meeting> {
  return request<Meeting>(`/meetings/${id}/reprocess`, { method: "POST" });
}

export async function uploadMeeting(title: string, file: File): Promise<Meeting> {
  const token = getToken();
  const form = new FormData();
  form.set("file", file);

  // Deliberately NOT retried: if the first attempt reached the server but
  // the response was lost, a retry would upload and fully process the same
  // meeting a second time (duplicate rows in the list).
  const response = await fetch(
    `${API_BASE_URL}/meetings?${new URLSearchParams({ title }).toString()}`,
    {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      body: form,
    }
  );
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail || `Upload failed: ${response.status}`);
  }
  return response.json();
}

export async function syncGithubIssues(meetingId: string, repo?: string) {
  return request<{
    repo: string;
    created: { action_item_index: number; issue_number: number; issue_url: string; title: string }[];
    already_synced: { action_item_index: number; issue_number: number; issue_url: string; title: string }[];
  }>(`/meetings/${meetingId}/integrations/github/sync`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo: repo || null }),
  });
}

export async function syncJiraIssues(meetingId: string, projectKey?: string) {
  return request<{
    project_key: string;
    created: { action_item_index: number; issue_key: string; issue_url: string; summary: string }[];
    already_synced: { action_item_index: number; issue_key: string; issue_url: string; summary: string }[];
  }>(`/meetings/${meetingId}/integrations/jira/sync`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_key: projectKey || null }),
  });
}

export async function listOrgUsers(): Promise<OrgUser[]> {
  return request<OrgUser[]>("/admin/users");
}

export async function deactivateUser(userId: string): Promise<OrgUser> {
  return request<OrgUser>(`/admin/users/${userId}/deactivate`, { method: "PATCH" });
}

export async function updateUserRole(
  userId: string,
  role: "owner" | "admin" | "member"
): Promise<OrgUser> {
  return request<OrgUser>(`/admin/users/${userId}/role`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role }),
  });
}

export async function getAuditLog(): Promise<AuditLogEntry[]> {
  return request<AuditLogEntry[]>("/admin/audit-log");
}

export async function getAnalyticsOverview(days = 90): Promise<AnalyticsOverview> {
  return request<AnalyticsOverview>(`/analytics/overview?days=${days}`);
}

export async function askChat(question: string) {
  return request<{ answer: string; sources: { meeting_id: string; meeting_title: string; excerpt: string }[] }>(
    "/chat",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }
  );
}