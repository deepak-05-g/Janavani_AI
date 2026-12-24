export type ReviewStatus = "pending" | "approved" | "needs_correction" | "rejected";

export interface UserSummary {
  id: string;
  username: string;
  display_name: string;
  role: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
}

export interface FormContractItem {
  template_id: string;
  version: number;
  title: string;
  question_order: string[];
  required_fields: string[];
  field_count: number;
  schema: {
    properties: Record<
      string,
      {
        title: string;
        type: string;
        "x-question-kn"?: string;
        "x-extractor"?: string;
      }
    >;
  };
}

export interface AuditEvent {
  id: number;
  event_type: string;
  actor_username: string | null;
  submission_uuid: string | null;
  template_id: string | null;
  detail: string;
  created_at: string;
}

export interface SubmissionSummary {
  record_id: string;
  submission_id: string;
  template_id: string;
  template_version: number;
  applicant_name: string | null;
  village: string | null;
  district: string | null;
  masked_fields: string[];
  fields: Record<string, string | number | boolean>;
  review_flags: string[];
  review_status: ReviewStatus;
  reviewer_notes: string | null;
  reviewed_at: string | null;
  received_at: string;
  submitter_username: string;
}

export interface SubmissionDetail extends SubmissionSummary {
  confirmed_fields: string[];
  final_confirmed: boolean;
  reviewer_username: string | null;
  audit_events: AuditEvent[];
}

export interface SubmissionStats {
  total: number;
  pending: number;
  approved: number;
  needs_correction: number;
  rejected: number;
  flagged: number;
}

export interface SubmissionListResponse {
  items: SubmissionSummary[];
  total: number;
  page: number;
  page_size: number;
  stats: SubmissionStats;
}

export interface AuditListResponse {
  items: AuditEvent[];
  total: number;
  page: number;
  page_size: number;
}
