import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";

const DEMO_LIST = {
  items: [
    {
      record_id: "rec-1",
      submission_id: "00000000-0000-4000-8000-000000000001",
      template_id: "agricultural_loan",
      template_version: 1,
      applicant_name: "Nila Demo",
      village: "Samplepura",
      district: "Mandya",
      masked_fields: ["survey_number"],
      fields: {
        applicant_name: "Nila Demo",
        survey_number: "••••2A",
        requested_loan_amount: 25000,
      },
      review_flags: ["applicant_name"],
      review_status: "pending",
      reviewer_notes: null,
      reviewed_at: null,
      received_at: "2026-12-24T15:00:00Z",
      submitter_username: "submitter@janavani.demo",
    },
  ],
  total: 1,
  page: 1,
  page_size: 10,
  stats: {
    total: 1,
    pending: 1,
    approved: 0,
    needs_correction: 0,
    rejected: 0,
    flagged: 1,
  },
};

const DEMO_DETAIL = {
  ...DEMO_LIST.items[0],
  confirmed_fields: ["applicant_name", "survey_number", "requested_loan_amount"],
  final_confirmed: true,
  reviewer_username: null,
  audit_events: [
    {
      id: 1,
      event_type: "submission.created",
      actor_username: "submitter@janavani.demo",
      submission_uuid: "00000000-0000-4000-8000-000000000001",
      template_id: "agricultural_loan",
      detail: "Accepted agricultural_loan v1 (1 flagged fields).",
      created_at: "2026-12-24T15:00:00Z",
    },
  ],
};

describe("Admin Dashboard", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("signs in, renders masked submission detail, and approves submission", async () => {
    let reviewed = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/v1/auth/login")) {
          return new Response(
            JSON.stringify({
              access_token: "tok-1",
              token_type: "bearer",
              expires_in: 3600,
              user: {
                id: "u1",
                username: "reviewer@janavani.demo",
                display_name: "Bank Reviewer (Demo)",
                role: "reviewer",
              },
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/v1/auth/me")) {
          return new Response(
            JSON.stringify({
              id: "u1",
              username: "reviewer@janavani.demo",
              display_name: "Bank Reviewer (Demo)",
              role: "reviewer",
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/v1/forms")) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        if (url.includes("/v1/submissions?") || url.endsWith("/v1/submissions")) {
          return new Response(JSON.stringify(DEMO_LIST), { status: 200 });
        }
        if (url.endsWith("/review") && init?.method === "POST") {
          reviewed = true;
          return new Response(
            JSON.stringify({ ...DEMO_DETAIL, review_status: "approved", reviewer_notes: "Looks good" }),
            { status: 200 },
          );
        }
        if (url.includes("/v1/submissions/")) {
          return new Response(
            JSON.stringify(reviewed ? { ...DEMO_DETAIL, review_status: "approved" } : DEMO_DETAIL),
            { status: 200 },
          );
        }
        return new Response("Not found", { status: 404 });
      }),
    );

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("Password"), "demo-reviewer-pass");
    await user.click(screen.getByRole("button", { name: /Sign In/i }));

    await waitFor(() => {
      expect(screen.getByText("Nila Demo")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Inspect/i }));
    await waitFor(() => {
      expect(screen.getByText("••••2A")).toBeInTheDocument();
    });

    await user.type(screen.getByPlaceholderText(/Optional reviewer notes/i), "Looks good");
    await user.click(screen.getByRole("button", { name: /^Approve$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Submission marked as approved/i)).toBeInTheDocument();
    });
  });

  it("shows empty and error states gracefully", async () => {
    window.sessionStorage.setItem("janavani_admin_token", "tok-1");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/v1/auth/me")) {
          return new Response(
            JSON.stringify({
              id: "u1",
              username: "reviewer@janavani.demo",
              display_name: "Bank Reviewer (Demo)",
              role: "reviewer",
            }),
            { status: 200 },
          );
        }
        if (url.endsWith("/v1/forms")) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: "Database timeout" }), { status: 503 });
      }),
    );

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Database timeout");
    });
  });

  it("supports filtering, pagination, and audit log view", async () => {
    window.sessionStorage.setItem("janavani_admin_token", "tok-1");
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            username: "reviewer@janavani.demo",
            display_name: "Bank Reviewer (Demo)",
            role: "reviewer",
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/v1/forms")) {
        return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
      }
      if (url.includes("/v1/audit-events")) {
        return new Response(
          JSON.stringify({
            items: DEMO_DETAIL.audit_events,
            total: 1,
            page: 1,
            page_size: 20,
          }),
          { status: 200 },
        );
      }
      return new Response(
        JSON.stringify({ ...DEMO_LIST, total: 15 }),
        { status: 200 },
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Nila Demo")).toBeInTheDocument();
      expect(screen.getByText(/Showing page 1 of 2/i)).toBeInTheDocument();
    });

    await user.selectOptions(screen.getByLabelText("Filter by form template"), "agricultural_loan");
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("template_id=agricultural_loan"),
        expect.anything(),
      );
    });

    await user.click(screen.getByRole("button", { name: /Audit History/i }));
    await waitFor(() => {
      expect(screen.getByText("submission.created")).toBeInTheDocument();
    });
  });
});
