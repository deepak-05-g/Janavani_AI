import type {
  AuditListResponse,
  FormContractItem,
  LoginResponse,
  SubmissionDetail,
  SubmissionListResponse,
  UserSummary,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  const text = await response.text();
  let parsed: Record<string, unknown> | null = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      parsed = null;
    }
  }
  if (!response.ok) {
    const detail = parsed?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : `Request failed with HTTP ${response.status}`;
    throw new ApiError(response.status, message);
  }
  return (parsed as unknown) as T;
}

export const api = {
  login(username: string, password: string): Promise<LoginResponse> {
    return request<LoginResponse>("/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  },

  me(token: string): Promise<UserSummary> {
    return request<UserSummary>("/v1/auth/me", {}, token);
  },

  listForms(): Promise<{ items: FormContractItem[]; total: number }> {
    return request<{ items: FormContractItem[]; total: number }>("/v1/forms");
  },

  listSubmissions(
    token: string,
    params: {
      search?: string;
      template_id?: string;
      review_status?: string;
      flagged_only?: boolean;
      page?: number;
      page_size?: number;
    },
  ): Promise<SubmissionListResponse> {
    const qs = new URLSearchParams();
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.template_id) qs.set("template_id", params.template_id);
    if (params.review_status) qs.set("review_status", params.review_status);
    if (params.flagged_only) qs.set("flagged_only", "true");
    qs.set("page", String(params.page ?? 1));
    qs.set("page_size", String(params.page_size ?? 10));
    return request<SubmissionListResponse>(`/v1/submissions?${qs.toString()}`, {}, token);
  },

  getSubmissionDetail(token: string, id: string): Promise<SubmissionDetail> {
    return request<SubmissionDetail>(`/v1/submissions/${encodeURIComponent(id)}`, {}, token);
  },

  reviewSubmission(
    token: string,
    id: string,
    decision: "approved" | "needs_correction" | "rejected",
    notes: string,
  ): Promise<SubmissionDetail> {
    return request<SubmissionDetail>(
      `/v1/submissions/${encodeURIComponent(id)}/review`,
      {
        method: "POST",
        body: JSON.stringify({ decision, notes }),
      },
      token,
    );
  },

  listAuditEvents(token: string, page = 1, pageSize = 20): Promise<AuditListResponse> {
    return request<AuditListResponse>(
      `/v1/audit-events?page=${page}&page_size=${pageSize}`,
      {},
      token,
    );
  },
};
