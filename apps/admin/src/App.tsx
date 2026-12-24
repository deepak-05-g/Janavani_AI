import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Clock,
  Eye,
  FileCheck2,
  FileText,
  Filter,
  History,
  LogOut,
  Printer,
  RefreshCw,
  Search,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { ApiError, api } from "./api";
import type {
  AuditEvent,
  FormContractItem,
  ReviewStatus,
  SubmissionDetail,
  SubmissionStats,
  SubmissionSummary,
  UserSummary,
} from "./types";

const TOKEN_STORAGE_KEY = "janavani_admin_token";

const TEMPLATE_LABELS: Record<string, string> = {
  agricultural_loan: "Agricultural Loan",
  bank_account: "Bank Account",
  agricultural_insurance: "Agricultural Insurance",
};

const STATUS_STYLE: Record<ReviewStatus, string> = {
  pending: "bg-amber-100 text-amber-800 border-amber-200",
  approved: "bg-emerald-100 text-emerald-800 border-emerald-200",
  needs_correction: "bg-orange-100 text-orange-800 border-orange-200",
  rejected: "bg-rose-100 text-rose-800 border-rose-200",
};

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export function App() {
  const [token, setToken] = useState<string | null>(() => {
    try {
      return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
    } catch {
      return null;
    }
  });
  const [user, setUser] = useState<UserSummary | null>(null);
  const [authChecking, setAuthChecking] = useState<boolean>(Boolean(token));

  // Login form state
  const [username, setUsername] = useState("reviewer@janavani.demo");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loginBusy, setLoginBusy] = useState(false);

  // Dashboard tabs & data
  const [tab, setTab] = useState<"submissions" | "audit">("submissions");
  const [formsMap, setFormsMap] = useState<Record<string, FormContractItem>>({});
  const [submissions, setSubmissions] = useState<SubmissionSummary[]>([]);
  const [stats, setStats] = useState<SubmissionStats>({
    total: 0,
    pending: 0,
    approved: 0,
    needs_correction: 0,
    rejected: 0,
    flagged: 0,
  });
  const [totalSubmissions, setTotalSubmissions] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 10;

  // Filters
  const [search, setSearch] = useState("");
  const [templateFilter, setTemplateFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);

  const [loadingList, setLoadingList] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  // Detail & review
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<SubmissionDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewMessage, setReviewMessage] = useState<string | null>(null);

  // Audit feed
  const [auditItems, setAuditItems] = useState<AuditEvent[]>([]);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditPage, setAuditPage] = useState(1);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  const signOut = useCallback(() => {
    setToken(null);
    setUser(null);
    setDetail(null);
    setSelectedId(null);
    try {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    if (!token) {
      setAuthChecking(false);
      return;
    }
    let active = true;
    setAuthChecking(true);
    Promise.all([api.me(token), api.listForms()])
      .then(([me, forms]) => {
        if (!active) return;
        setUser(me);
        const map: Record<string, FormContractItem> = {};
        for (const item of forms.items) {
          map[`${item.template_id}.v${item.version}`] = item;
        }
        setFormsMap(map);
      })
      .catch(() => {
        if (active) signOut();
      })
      .finally(() => {
        if (active) setAuthChecking(false);
      });
    return () => {
      active = false;
    };
  }, [token, signOut]);

  const fetchSubmissions = useCallback(async () => {
    if (!token || !user) return;
    setLoadingList(true);
    setListError(null);
    try {
      const res = await api.listSubmissions(token, {
        search,
        template_id: templateFilter || undefined,
        review_status: statusFilter || undefined,
        flagged_only: flaggedOnly,
        page,
        page_size: pageSize,
      });
      setSubmissions(res.items);
      setTotalSubmissions(res.total);
      setStats(res.stats);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        signOut();
        return;
      }
      setListError(err instanceof Error ? err.message : "Failed to load submissions.");
    } finally {
      setLoadingList(false);
    }
  }, [token, user, search, templateFilter, statusFilter, flaggedOnly, page, signOut]);

  const fetchAudit = useCallback(async () => {
    if (!token || !user) return;
    setLoadingAudit(true);
    setAuditError(null);
    try {
      const res = await api.listAuditEvents(token, auditPage, 20);
      setAuditItems(res.items);
      setAuditTotal(res.total);
    } catch (err) {
      setAuditError(err instanceof Error ? err.message : "Failed to load audit history.");
    } finally {
      setLoadingAudit(false);
    }
  }, [token, user, auditPage]);

  useEffect(() => {
    if (user && tab === "submissions") {
      void fetchSubmissions();
    }
  }, [user, tab, fetchSubmissions]);

  useEffect(() => {
    if (user && tab === "audit") {
      void fetchAudit();
    }
  }, [user, tab, fetchAudit]);

  const openDetail = async (submissionId: string) => {
    if (!token) return;
    setSelectedId(submissionId);
    setLoadingDetail(true);
    setDetailError(null);
    setReviewMessage(null);
    try {
      const d = await api.getSubmissionDetail(token, submissionId);
      setDetail(d);
      setReviewNotes(d.reviewer_notes ?? "");
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Failed to load submission detail.");
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleReview = async (decision: "approved" | "needs_correction" | "rejected") => {
    if (!token || !detail) return;
    setReviewBusy(true);
    setReviewMessage(null);
    try {
      const updated = await api.reviewSubmission(token, detail.submission_id, decision, reviewNotes);
      setDetail(updated);
      setReviewMessage(`Submission marked as ${decision.replace("_", " ")}.`);
      void fetchSubmissions();
    } catch (err) {
      setReviewMessage(err instanceof Error ? err.message : "Review update failed.");
    } finally {
      setReviewBusy(false);
    }
  };

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setLoginBusy(true);
    setLoginError(null);
    try {
      const res = await api.login(username, password);
      if (res.user.role === "submitter") {
        setLoginError("Submitter accounts cannot access the reviewer dashboard.");
        return;
      }
      try {
        window.sessionStorage.setItem(TOKEN_STORAGE_KEY, res.access_token);
      } catch {
        // ignore storage errors
      }
      setUser(res.user);
      setToken(res.access_token);
      setPassword("");
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Unable to sign in.");
    } finally {
      setLoginBusy(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(totalSubmissions / pageSize));
  const activeSchema = useMemo(() => {
    if (!detail) return undefined;
    return formsMap[`${detail.template_id}.v${detail.template_version}`];
  }, [detail, formsMap]);

  if (authChecking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-6 py-4 shadow-sm">
          <RefreshCw className="h-5 w-5 animate-spin text-emerald-700" />
          <span className="text-sm font-medium text-slate-700">Verifying reviewer session...</span>
        </div>
      </div>
    );
  }

  if (!token || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-emerald-50 via-slate-50 to-sky-50 p-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-lg">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-700 text-white">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">Janavani AI Reviewer Portal</h1>
              <p className="text-xs text-slate-500">Fictional Institution · Authorized Review Console</p>
            </div>
          </div>

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label htmlFor="username" className="mb-1 block text-sm font-medium text-slate-700">
                Reviewer Username
              </label>
              <input
                id="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-sm font-medium text-slate-700">
                Password
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>

            {loginError && (
              <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                {loginError}
              </div>
            )}

            <button
              type="submit"
              disabled={loginBusy}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
            >
              {loginBusy ? "Signing in..." : "Sign In"}
            </button>
          </form>

          <p className="mt-5 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
            Sensitive identifiers such as survey numbers remain masked in reviewer views. Audio recordings and
            unconfirmed transcripts are never stored on the server.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="no-print border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-700 text-white">
              <FileCheck2 className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold text-slate-900">Janavani AI Dashboard</h1>
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                  Fictional Demo Institution
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Offline-first Kannada voice submissions · Masked identifier governance
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <p className="text-sm font-medium text-slate-800">{user.display_name}</p>
              <p className="text-xs uppercase tracking-wide text-slate-500">{user.role}</p>
            </div>
            <button
              type="button"
              onClick={signOut}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <LogOut className="h-4 w-4" />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <div className="no-print mb-6 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-xs">
            <button
              type="button"
              onClick={() => setTab("submissions")}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${
                tab === "submissions" ? "bg-emerald-700 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <ClipboardList className="h-4 w-4" />
              Submissions
            </button>
            <button
              type="button"
              onClick={() => setTab("audit")}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${
                tab === "audit" ? "bg-emerald-700 text-white" : "text-slate-600 hover:bg-slate-50"
              }`}
            >
              <History className="h-4 w-4" />
              Audit History
            </button>
          </div>

          <button
            type="button"
            onClick={() => (tab === "submissions" ? void fetchSubmissions() : void fetchAudit())}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        </div>

        {tab === "submissions" ? (
          <div className="space-y-6">
            {/* Stats cards */}
            <section className="no-print grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              <StatCard label="Total Synced" value={stats.total} icon={<FileText className="h-4 w-4 text-slate-600" />} />
              <StatCard label="Pending Review" value={stats.pending} icon={<Clock className="h-4 w-4 text-amber-600" />} />
              <StatCard label="Approved" value={stats.approved} icon={<CheckCircle2 className="h-4 w-4 text-emerald-700" />} />
              <StatCard
                label="Correction / Rejected"
                value={stats.needs_correction + stats.rejected}
                icon={<XCircle className="h-4 w-4 text-rose-600" />}
              />
              <StatCard
                label="Voice / Model Flagged"
                value={stats.flagged}
                icon={<AlertTriangle className="h-4 w-4 text-sky-700" />}
              />
            </section>

            {/* Filters */}
            <section className="no-print rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="grid gap-3 md:grid-cols-4">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    type="search"
                    aria-label="Search submissions"
                    placeholder="Search applicant, village, district, ID..."
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                    className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-emerald-600 focus:outline-none"
                  />
                </div>

                <select
                  aria-label="Filter by form template"
                  value={templateFilter}
                  onChange={(e) => {
                    setTemplateFilter(e.target.value);
                    setPage(1);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">All Form Types</option>
                  <option value="agricultural_loan">Agricultural Loan</option>
                  <option value="bank_account">Bank Account</option>
                  <option value="agricultural_insurance">Agricultural Insurance</option>
                </select>

                <select
                  aria-label="Filter by review status"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setPage(1);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">All Statuses</option>
                  <option value="pending">Pending</option>
                  <option value="approved">Approved</option>
                  <option value="needs_correction">Needs Correction</option>
                  <option value="rejected">Rejected</option>
                </select>

                <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={flaggedOnly}
                    onChange={(e) => {
                      setFlaggedOnly(e.target.checked);
                      setPage(1);
                    }}
                    className="h-4 w-4 rounded border-slate-300 text-emerald-700"
                  />
                  <Filter className="h-4 w-4 text-slate-500" />
                  Flagged fields only
                </label>
              </div>
            </section>

            {/* Main grid: Table + Detail */}
            <div className="grid gap-6 lg:grid-cols-12">
              <div className={`no-print ${selectedId ? "lg:col-span-7" : "lg:col-span-12"}`}>
                <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
                  {loadingList ? (
                    <div className="p-8 text-center text-sm text-slate-500">Loading submissions...</div>
                  ) : listError ? (
                    <div role="alert" className="p-6 text-center">
                      <p className="text-sm font-medium text-rose-700">{listError}</p>
                      <button
                        type="button"
                        onClick={() => void fetchSubmissions()}
                        className="mt-3 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Retry
                      </button>
                    </div>
                  ) : submissions.length === 0 ? (
                    <div className="p-8 text-center text-sm text-slate-500">
                      No submissions match the current filters.
                    </div>
                  ) : (
                    <>
                      <div className="overflow-x-auto">
                        <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                            <tr>
                              <th className="px-4 py-3">Applicant</th>
                              <th className="px-4 py-3">Form</th>
                              <th className="px-4 py-3">Location</th>
                              <th className="px-4 py-3">Flags</th>
                              <th className="px-4 py-3">Status</th>
                              <th className="px-4 py-3 text-right">Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {submissions.map((item) => (
                              <tr
                                key={item.record_id}
                                className={selectedId === item.submission_id ? "bg-emerald-50/50" : "hover:bg-slate-50"}
                              >
                                <td className="px-4 py-3">
                                  <div className="font-medium text-slate-900">{item.applicant_name || "—"}</div>
                                  <div className="font-mono text-xs text-slate-500">
                                    {item.submission_id.slice(0, 8)}…
                                  </div>
                                </td>
                                <td className="px-4 py-3">
                                  <div className="text-slate-800">
                                    {TEMPLATE_LABELS[item.template_id] || item.template_id}
                                  </div>
                                  <div className="text-xs text-slate-500">v{item.template_version}</div>
                                </td>
                                <td className="px-4 py-3 text-slate-700">
                                  {[item.village, item.district].filter(Boolean).join(", ") || "—"}
                                </td>
                                <td className="px-4 py-3">
                                  {item.review_flags.length > 0 ? (
                                    <span className="inline-flex items-center gap-1 rounded-full bg-sky-100 px-2.5 py-0.5 text-xs font-medium text-sky-800">
                                      {item.review_flags.length} flagged
                                    </span>
                                  ) : (
                                    <span className="text-xs text-slate-400">None</span>
                                  )}
                                </td>
                                <td className="px-4 py-3">
                                  <span
                                    className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[item.review_status]}`}
                                  >
                                    {item.review_status.replace("_", " ")}
                                  </span>
                                </td>
                                <td className="px-4 py-3 text-right">
                                  <button
                                    type="button"
                                    onClick={() => void openDetail(item.submission_id)}
                                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                                  >
                                    <Eye className="h-3.5 w-3.5" />
                                    Inspect
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
                        <span>
                          Showing page {page} of {totalPages} ({totalSubmissions} records)
                        </span>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={page <= 1}
                            onClick={() => setPage((p) => Math.max(1, p - 1))}
                            className="rounded-md border border-slate-300 px-2.5 py-1 disabled:opacity-40"
                          >
                            Previous
                          </button>
                          <button
                            type="button"
                            disabled={page >= totalPages}
                            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                            className="rounded-md border border-slate-300 px-2.5 py-1 disabled:opacity-40"
                          >
                            Next
                          </button>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              </div>

              {selectedId && (
                <div className="lg:col-span-5">
                  <div className="print-only-sheet rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                    {loadingDetail ? (
                      <div className="py-12 text-center text-sm text-slate-500">Loading submission detail...</div>
                    ) : detailError ? (
                      <div role="alert" className="text-sm text-rose-700">
                        {detailError}
                      </div>
                    ) : detail ? (
                      <div className="space-y-5">
                        <div className="flex items-start justify-between gap-3 border-b border-slate-200 pb-4">
                          <div>
                            <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                              {TEMPLATE_LABELS[detail.template_id] || detail.template_id} · v{detail.template_version}
                            </p>
                            <h2 className="text-lg font-bold text-slate-900">
                              {detail.applicant_name || "Submission Detail"}
                            </h2>
                            <p className="font-mono text-xs text-slate-500">{detail.submission_id}</p>
                            <p className="mt-1 text-xs text-slate-500">
                              Received {formatDate(detail.received_at)} · Submitter {detail.submitter_username}
                            </p>
                          </div>
                          <div className="no-print flex gap-2">
                            <button
                              type="button"
                              onClick={() => window.print()}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              <Printer className="h-3.5 w-3.5" />
                              Print / PDF
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedId(null);
                                setDetail(null);
                              }}
                              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                            >
                              Close
                            </button>
                          </div>
                        </div>

                        {detail.masked_fields.length > 0 && (
                          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                            Sensitive identifiers masked ({detail.masked_fields.join(", ")}). Reviewers see display-masked
                            values only.
                          </div>
                        )}

                        <div className="space-y-2">
                          <h3 className="text-sm font-semibold text-slate-800">Confirmed Form Fields</h3>
                          <dl className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                            {Object.entries(detail.fields).map(([key, val]) => {
                              const label = activeSchema?.schema?.properties?.[key]?.title || key;
                              const isFlagged = detail.review_flags.includes(key);
                              const isMasked = detail.masked_fields.includes(key);
                              return (
                                <div key={key} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                                  <dt className="text-slate-600">
                                    <span>{label}</span>
                                    {isFlagged && (
                                      <span className="ml-2 rounded bg-sky-100 px-1.5 py-0.5 text-[11px] font-medium text-sky-800">
                                        Flagged
                                      </span>
                                    )}
                                    {isMasked && (
                                      <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                                        Masked
                                      </span>
                                    )}
                                  </dt>
                                  <dd className="font-mono text-right font-medium text-slate-900">{String(val)}</dd>
                                </div>
                              );
                            })}
                          </dl>
                        </div>

                        <div className="no-print space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
                          <div className="flex items-center justify-between">
                            <h3 className="text-sm font-semibold text-slate-800">Reviewer Decision</h3>
                            <span
                              className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[detail.review_status]}`}
                            >
                              {detail.review_status.replace("_", " ")}
                            </span>
                          </div>
                          <textarea
                            rows={2}
                            value={reviewNotes}
                            onChange={(e) => setReviewNotes(e.target.value)}
                            placeholder="Optional reviewer notes..."
                            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                          />
                          {reviewMessage && (
                            <p className="text-xs font-medium text-emerald-700">{reviewMessage}</p>
                          )}
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              disabled={reviewBusy}
                              onClick={() => void handleReview("approved")}
                              className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              disabled={reviewBusy}
                              onClick={() => void handleReview("needs_correction")}
                              className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
                            >
                              Needs Correction
                            </button>
                            <button
                              type="button"
                              disabled={reviewBusy}
                              onClick={() => void handleReview("rejected")}
                              className="rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
                            >
                              Reject
                            </button>
                          </div>
                        </div>

                        <div className="space-y-2">
                          <h3 className="text-sm font-semibold text-slate-800">Submission Audit Timeline</h3>
                          <ul className="space-y-2">
                            {detail.audit_events.map((ev) => (
                              <li key={ev.id} className="rounded-lg border border-slate-200 px-3 py-2 text-xs">
                                <div className="flex items-center justify-between font-medium text-slate-800">
                                  <span>{ev.event_type}</span>
                                  <span className="text-slate-500">{formatDate(ev.created_at)}</span>
                                </div>
                                <p className="mt-0.5 text-slate-600">{ev.detail}</p>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    ) : null}
                  </div>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
            {loadingAudit ? (
              <div className="p-8 text-center text-sm text-slate-500">Loading audit events...</div>
            ) : auditError ? (
              <div role="alert" className="p-6 text-center text-sm text-rose-700">
                {auditError}
              </div>
            ) : auditItems.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">No audit events recorded yet.</div>
            ) : (
              <>
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                    <tr>
                      <th className="px-4 py-3">Timestamp</th>
                      <th className="px-4 py-3">Event</th>
                      <th className="px-4 py-3">Actor</th>
                      <th className="px-4 py-3">Submission</th>
                      <th className="px-4 py-3">Detail</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditItems.map((ev) => (
                      <tr key={ev.id}>
                        <td className="px-4 py-2.5 text-xs text-slate-500">{formatDate(ev.created_at)}</td>
                        <td className="px-4 py-2.5 font-mono text-xs text-slate-800">{ev.event_type}</td>
                        <td className="px-4 py-2.5 text-xs text-slate-700">{ev.actor_username || "—"}</td>
                        <td className="px-4 py-2.5 font-mono text-xs text-slate-500">
                          {ev.submission_uuid ? `${ev.submission_uuid.slice(0, 8)}…` : "—"}
                        </td>
                        <td className="px-4 py-2.5 text-xs text-slate-700">{ev.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
                  <span>{auditTotal} audit events</span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={auditPage <= 1}
                      onClick={() => setAuditPage((p) => Math.max(1, p - 1))}
                      className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={auditPage * 20 >= auditTotal}
                      onClick={() => setAuditPage((p) => p + 1)}
                      className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

function StatCard({ label, value, icon }: { label: string; value: number; icon: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        {icon}
      </div>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
    </div>
  );
}
