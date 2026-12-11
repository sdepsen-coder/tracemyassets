export type User = {
  id: number;
  email: string;
  plan_type: string;
  created_at: string;
  /** Only the sign-in check ("/auth/me") says; the server enforces it. */
  is_admin?: boolean;
  /** False only while the address still has to be confirmed. */
  email_verified?: boolean;
};

export type AdminOverview = {
  users_total: number;
  users_new_24h: number;
  users_new_7d: number;
  users_active_24h: number;
  users_active_7d: number;
  suspended_users: number;
  assets_total: number;
  scans_24h: number;
  scans_7d: number;
  deep_scans_24h: number;
  deep_scans_7d: number;
  feedback_total: number;
  feedback_7d: number;
  failed_sign_ins_24h: number;
  sign_ups_by_day: Array<[string, number]>;
  serpapi: {
    used_today: number;
    used_this_month: number;
    daily_limit: number;
    monthly_limit: number;
  };
  vision: {
    used_today: number;
    used_this_month: number;
    daily_limit: number;
    monthly_limit: number;
  };
  event_retention_days: number;
  revenue_this_month: AdminRevenue[];
  revenue_last_month: AdminRevenue[];
  paid_subscribers: number;
  paid_subscribers_by_plan: Record<string, number>;
  subscriptions_canceling: number;
  subscriptions_past_due: number;
  activation_7d: AdminActivation;
  activation_30d: AdminActivation;
  /** Verdict buttons pressed on results in the last 7 days, by verdict. */
  match_verdicts_7d: Record<string, number>;
};

/** Accounts created in a window and how many went on to use the product. */
export type AdminActivation = {
  new_users: number;
  with_artwork: number;
  with_scan: number;
};

/** Money in the lowest unit of the currency (cents for USD), as Paddle reports it. */
export type AdminRevenue = {
  currency_code: string;
  payments: number;
  total: number;
  refunded: number;
  net: number;
};

export type AdminEvent = {
  id: number;
  event_type: string;
  user_id: number | null;
  email: string | null;
  ip_address: string | null;
  user_agent: string | null;
  detail: string | null;
  created_at: string;
};

export type AdminScanDiagnostics = {
  candidates: number;
  image_unreachable: number;
  no_image_address: number;
  not_comparable: number;
  below_threshold: number;
  page_unreadable: number;
  page_unrelated: number;
  page_gone: number;
  recorded: number;
  best_similarity_percent: number | null;
  providers_asked: number;
  provider_failures: number;
};

export type AdminUserRow = {
  id: number;
  email: string;
  plan_type: string;
  created_at: string;
  credits: number;
  assets: number;
  last_sign_in: string | null;
  suspended: boolean;
  is_admin: boolean;
  email_verified: boolean;
  /** The "?ref=" tag of the link the person signed up from, if any. */
  signup_ref: string | null;
  /** Possible matches across all artworks, and finished scans. */
  matches: number;
  scans: number;
  subscription_status: string | null;
  subscription_plan: string | null;
  subscription_interval: string | null;
  renews_at: string | null;
  cancels_at: string | null;
};

export type AdminSubscription = {
  subscription_id: string;
  customer_id: string;
  status: string;
  plan: string | null;
  interval: string | null;
  price_id: string | null;
  started_at: string | null;
  current_period_end: string | null;
  scheduled_action: string | null;
  scheduled_at: string | null;
  has_access: boolean;
  updated_at: string;
};

export type AdminAdjustment = {
  adjustment_id: string;
  transaction_id: string;
  action: string;
  type: string | null;
  status: string;
  reason: string | null;
  currency_code: string;
  total: number;
  created_at: string;
};

export type AdminPayment = {
  transaction_id: string;
  kind: "plan" | "pack" | "other" | string;
  plan: string | null;
  interval: string | null;
  credits: number | null;
  status: string;
  origin: string | null;
  subscription_id: string | null;
  currency_code: string;
  subtotal: number;
  tax: number;
  total: number;
  fee: number | null;
  earnings: number | null;
  billed_at: string;
  refunded: number;
  adjustments: AdminAdjustment[];
};

export type AdminUserFilters = {
  q?: string;
  plan?: string;
  subscription?: string;
  paid?: "true" | "false";
  offset?: number;
};

export type AdminFeedbackRow = {
  id: number;
  user_id: number;
  email: string | null;
  kind: string;
  verdict: string | null;
  similarity_percent: number | null;
  overall_signal: string | null;
  source_kind: string | null;
  message: string | null;
  answers: Record<string, unknown> | null;
  created_at: string;
};

export type AdminUserDetail = {
  user: AdminUserRow;
  subscriptions: AdminSubscription[];
  payments: AdminPayment[];
  other_adjustments: AdminAdjustment[];
  paid_totals: Array<{
    currency_code: string;
    payments: number;
    total: number;
    refunded: number;
  }>;
  suspension_reason: string | null;
  assets_list: Array<{
    id: number;
    title: string;
    status: string;
    created_at: string;
    /** Finished scans, candidates looked at, possible matches found. */
    scans: number;
    candidates: number;
    matches: number;
    last_scan_status: string | null;
    last_scan_at: string | null;
    /** "google-vision" is a Standard scan, "serpapi-lens" a Deep scan. */
    last_scan_provider: string | null;
    /** Why the newest scan's candidates did or did not become matches. */
    last_scan_diagnostics: AdminScanDiagnostics | null;
  }>;
  credit_entries: Array<{
    id: number;
    delta: number;
    reason: string;
    note: string | null;
    created_at: string;
  }>;
  ips: Array<{ ip_address: string; events: number; last_seen: string }>;
  events: AdminEvent[];
  feedback: AdminFeedbackRow[];
};

export type AdminPage<T> = { total: number; items: T[] };

export type Credentials = {
  email: string;
  password: string;
};

export type Asset = {
  id: number;
  user_id: number;
  title: string;
  original_url: string;
  thumbnail_url: string;
  watermarked_url: string | null;
  phash_value: string | null;
  status: "active" | "archived";
  created_at: string;
};

export type AssetStats = {
  total: number;
  active: number;
  archived: number;
  monitored: number;
};

export type WatermarkPayload = {
  asset_id: number;
  user_id: number;
  timestamp: number;
  nonce: string;
};

export type PHashComparison = {
  reference_hash: string;
  candidate_hash: string;
  hamming_distance: number;
  similarity_percent: number;
};

export type OrbComparison = {
  reference_keypoints: number;
  candidate_keypoints: number;
  good_matches: number;
  homography_inliers: number;
  inlier_ratio_percent: number | null;
};

export type CandidateVerification = {
  asset_id: number;
  watermark_verified: boolean;
  watermark_matches_reference: boolean;
  watermark_payload: WatermarkPayload | null;
  phash: PHashComparison;
  orb: OrbComparison;
  overall_signal:
    | "WATERMARK_VERIFIED"
    | "STRONG_VISUAL_MATCH"
    | "POSSIBLE_VISUAL_MATCH"
    | "WEAK_VISUAL_SIGNAL"
    | "NO_STRONG_VISUAL_MATCH";
  review_recommended: boolean;
};

export type MonitoringPreference = {
  id: number;
  asset_id: number;
  enabled: boolean;
  alert_threshold_percent: number;
  scan_frequency: "daily" | "weekly" | "monthly";
  last_scan_at: string | null;
  created_at: string;
  updated_at: string;
};

export type MonitoringPreferenceUpdate = {
  enabled: boolean;
  alert_threshold_percent: number;
  scan_frequency: "daily" | "weekly" | "monthly";
};

export type ScanJob = {
  id: number;
  asset_id: number;
  provider: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  started_at: string | null;
  completed_at: string | null;
  candidate_count: number;
  match_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
};

export type MatchRecord = {
  id: number;
  asset_id: number;
  scan_job_id: number | null;
  source_name: string | null;
  source_url: string | null;
  candidate_image_url: string | null;
  candidate_page_url: string | null;
  candidate_image_hash: string | null;
  similarity_percent: number;
  watermark_verified: boolean;
  watermark_matches_reference: boolean;
  overall_signal:
    | "WATERMARK_VERIFIED"
    | "STRONG_VISUAL_MATCH"
    | "POSSIBLE_VISUAL_MATCH"
    | "WEAK_VISUAL_SIGNAL"
    | "NO_STRONG_VISUAL_MATCH";
  review_status: "new" | "reviewing" | "confirmed" | "dismissed" | "archived";
  found_at: string;
  reviewed_at: string | null;
  dismissed_at: string | null;
  notes: string | null;
  source_locked: boolean;
  page_kind: MatchPageKind;
  found_by_deep_scan?: boolean;
  feedback_verdict: MatchVerdict | null;
  created_at: string;
  updated_at: string;
};

// What kind of page a match was found on (see backend page_kind.py).
export type MatchPageKind = "item" | "collection" | "page" | "image_only";

export type MatchVerdict =
  | "useful"
  | "irrelevant"
  | "unrelated"
  | "different";

export type SurveyAnswers = Partial<
  Record<"check_today" | "would_pay" | "if_found", string>
>;

export type FeedbackSubmission = {
  kind: "beta_survey" | "general";
  message?: string;
  answers?: SurveyAnswers;
};

export type MatchRecordUpdate = {
  review_status: "reviewing" | "confirmed" | "dismissed" | "archived";
  notes?: string;
};

export type MatchSummary = {
  new: number;
  reviewing: number;
  confirmed: number;
  dismissed: number;
  archived: number;
};

export type ScanDiagnostics = {
  candidates: number;
  no_image_address: number;
  image_unreachable: number;
  not_comparable: number;
  below_threshold: number;
  page_gone: number;
  page_unrelated: number;
  page_unreadable?: number;
  recorded: number;
  best_similarity_percent: number | null;
  providers_asked?: number;
  provider_failures?: number;
};

export type CreditsInfo = {
  balance: number;
  deep_scan_cost: number;
  recent: Array<{
    id: number;
    delta: number;
    reason:
      | "welcome"
      | "feedback"
      | "grant"
      | "deep_scan"
      | "refund"
      | "plan"
      | "expiry"
      | "purchase"
      | "purchase_refund"
      | "removal";
    created_at: string;
  }>;
};

export type CreditPack = {
  price_id: string;
  credits: number;
  /** US cents. */
  amount: number;
};

export type BillingConfig = {
  enabled: boolean;
  environment: string;
  client_token: string;
  prices: Record<string, Record<string, string>>;
  packs: CreditPack[];
};

export type BillingStatus = {
  user_id: number;
  email: string;
  plan_type: string;
  subscription: {
    plan: string;
    interval: string | null;
    status: string;
    cancels_on: string | null;
    renews_on: string | null;
    payment_problem: boolean;
  } | null;
};

export type UsageInfo = {
  plan_type: string;
  manual_scans: {
    used: number;
    /** null = the plan has no monthly limit */
    limit: number | null;
    remaining: number | null;
    resets_on: string;
  };
};

/** Looks close to the artwork but is NOT a confirmed copy. Not a match. */
export type SimilarImage = {
  source_name: string | null;
  source_url: string | null;
  candidate_image_url: string | null;
  candidate_page_url: string | null;
  similarity_percent: number;
  /** Where it was seen is hidden on plans that hide match sources. */
  source_locked: boolean;
};

export type AssetScan = {
  asset_id: number;
  provider: string;
  threshold_percent: number;
  scan_job: ScanJob;
  matches: MatchRecord[];
  diagnostics?: ScanDiagnostics | null;
  /** At most 5, only when no copy was confirmed. */
  similar_images?: SimilarImage[];
  // Deep scans only.
  credits_remaining?: number | null;
  credit_refunded?: boolean;
};

/** A Deep scan the server put in its background queue (HTTP 202). */
export type DeepScanQueued = {
  queued: true;
  task_id: number;
  status: "queued" | "running";
  credits_remaining: number | null;
};

export type DeepScanTask = {
  task_id: number;
  status: "queued" | "running" | "done" | "failed";
  position: number | null;
  result: AssetScan | null;
  error: string | null;
  credit_refunded: boolean;
  credits_remaining: number | null;
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

async function readError(response: Response): Promise<string> {
  const fallback = `Request failed (${response.status}).`;

  try {
    const body: unknown = await response.json();

    if (!isRecord(body)) return fallback;

    if (typeof body.detail === "string") {
      return body.detail;
    }

    if (Array.isArray(body.detail)) {
      const messages = body.detail
        .map((item: unknown) => {
          if (!isRecord(item) || typeof item.msg !== "string") {
            return null;
          }

          const location = Array.isArray(item.loc)
            ? item.loc.map(String).join(".")
            : "";

          return location ? `${location}: ${item.msg}` : item.msg;
        })
        .filter((message): message is string => message !== null);

      return messages.join(" • ") || fallback;
    }

    return fallback;
  } catch {
    return fallback;
  }
}

async function send(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(init.headers);

  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(path, {
    ...init,
    headers,
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
  });

  if (!response.ok) {
    throw new ApiError(response.status, await readError(response));
  }

  return response;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await send(path, init);

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

const DEEP_SCAN_POLL_MS = 3000;
const DEEP_SCAN_GIVE_UP_MS = 15 * 60 * 1000;
const DEEP_SCAN_MAX_NETWORK_HICCUPS = 5;

function pause(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }

    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);

    function onAbort() {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    }

    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

/**
 * Wait for a queued Deep scan and return its result, so callers get the same
 * AssetScan whether the server ran the scan inline or in the background.
 * A failed task has already had its credit returned.
 */
async function waitForDeepScan(
  assetId: number,
  taskId: number,
  signal?: AbortSignal,
): Promise<AssetScan> {
  const startedAt = Date.now();
  let hiccups = 0;

  while (Date.now() - startedAt < DEEP_SCAN_GIVE_UP_MS) {
    await pause(DEEP_SCAN_POLL_MS, signal);

    let task: DeepScanTask;

    try {
      task = await request<DeepScanTask>(
        `/api/v1/assets/${assetId}/deep-scan/${taskId}`,
        { signal },
      );
      hiccups = 0;
    } catch (err) {
      // A real answer from the server (signed out, not found) is final; a
      // dropped connection is retried a few times.
      if (
        err instanceof ApiError ||
        (err instanceof DOMException && err.name === "AbortError") ||
        ++hiccups > DEEP_SCAN_MAX_NETWORK_HICCUPS
      ) {
        throw err;
      }

      continue;
    }

    if (task.status === "done" && task.result) {
      return task.result;
    }

    if (task.status === "failed" || task.status === "done") {
      throw new ApiError(
        500,
        "The Deep scan could not be completed. Your credit was returned.",
      );
    }
  }

  throw new ApiError(
    504,
    "The Deep scan is taking longer than expected. Check Monitoring in a few minutes; if it failed, your credit is returned automatically.",
  );
}

export const api = {
  billingConfig: (signal?: AbortSignal) =>
    request<BillingConfig>("/api/v1/billing/config", { signal }),

  billingStatus: (signal?: AbortSignal) =>
    request<BillingStatus>("/api/v1/billing/status", { signal }),

  billingPortal: () =>
    request<{ url: string }>("/api/v1/billing/portal", { method: "POST" }),

  assetStats: (signal?: AbortSignal) =>
    request<AssetStats>("/api/v1/assets/stats", { signal }),

  register: (credentials: Credentials & { ref?: string }) =>
    request<User>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(credentials),
    }),

  login: (credentials: Credentials) =>
    request<User>("/api/v1/auth/session", {
      method: "POST",
      body: JSON.stringify(credentials),
    }),

  authProviders: (signal?: AbortSignal) =>
    request<{ google: boolean }>("/api/v1/auth/providers", { signal }),

  forgotPassword: (email: string) =>
    request<{ message: string }>("/api/v1/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  resetPassword: (token: string, password: string) =>
    request<{ message: string }>("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, password }),
    }),

  me: (signal?: AbortSignal) =>
    request<User>("/api/v1/auth/me", { signal }),

  logout: () =>
    request<void>("/api/v1/auth/logout", {
      method: "POST",
    }),

  downloadMyData: async () =>
    (await send("/api/v1/account/export")).blob(),

  deleteMyAccount: (confirmEmail: string, password: string) =>
    request<void>("/api/v1/account/delete", {
      method: "POST",
      body: JSON.stringify({ confirm_email: confirmEmail, password }),
    }),

  logoutEverywhere: () =>
    request<void>("/api/v1/auth/logout-all", {
      method: "POST",
    }),

  listAssets: (
    skip = 0,
    limit = 100,
    status: "active" | "archived" | "all" = "active",
    signal?: AbortSignal,
  ) =>
    request<Asset[]>(
      `/api/v1/assets?skip=${skip}&limit=${limit}&status=${status}`,
      { signal },
    ),

  archiveAsset: (
    assetId: number,
    archived: boolean,
    signal?: AbortSignal,
  ) =>
    request<Asset>(`/api/v1/assets/${assetId}/archive`, {
      method: "PATCH",
      body: JSON.stringify({ archived }),
      signal,
    }),

  deleteAsset: (assetId: number, signal?: AbortSignal) =>
    request<void>(`/api/v1/assets/${assetId}`, {
      method: "DELETE",
      signal,
    }),

  uploadAsset: (
    title: string,
    file: File,
    signal?: AbortSignal,
  ) => {
    const body = new FormData();
    body.append("title", title.trim());
    body.append("file", file);

    return request<Asset>("/api/v1/assets", {
      method: "POST",
      body,
      signal,
    });
  },

  thumbnail: async (
    assetId: number,
    signal?: AbortSignal,
  ): Promise<Blob> => {
    const response = await send(
      `/api/v1/assets/${assetId}/thumbnail`,
      { signal },
    );

    return response.blob();
  },

  downloadWatermarked: async (
    assetId: number,
    signal?: AbortSignal,
  ): Promise<Blob> => {
    const response = await send(
      `/api/v1/assets/${assetId}/download-watermarked`,
      { signal },
    );

    return response.blob();
  },

  downloadOriginal: async (
    assetId: number,
    signal?: AbortSignal,
  ): Promise<Blob> => {
    const response = await send(
      `/api/v1/assets/${assetId}/download`,
      { signal },
    );

    return response.blob();
  },

  verifyCandidate: (
    assetId: number,
    candidate: File,
    signal?: AbortSignal,
  ) => {
    const body = new FormData();
    body.append("candidate", candidate);

    return request<CandidateVerification>(
      `/api/v1/assets/${assetId}/verify-candidate`,
      {
        method: "POST",
        body,
        signal,
      },
    );
  },

  getMonitoring: (
    assetId: number,
    signal?: AbortSignal,
  ) =>
    request<MonitoringPreference>(
      `/api/v1/assets/${assetId}/monitoring`,
      { signal },
    ),

  updateMonitoring: (
    assetId: number,
    preference: MonitoringPreferenceUpdate,
    signal?: AbortSignal,
  ) =>
    request<MonitoringPreference>(
      `/api/v1/assets/${assetId}/monitoring`,
      {
        method: "PUT",
        body: JSON.stringify(preference),
        signal,
      },
    ),

  runScan: (
    assetId: number,
    signal?: AbortSignal,
  ) =>
    request<AssetScan>(
      `/api/v1/assets/${assetId}/scan`,
      {
        method: "POST",
        signal,
      },
    ),
  runDeepScan: async (
    assetId: number,
    signal?: AbortSignal,
  ): Promise<AssetScan> => {
    const response = await send(`/api/v1/assets/${assetId}/deep-scan`, {
      method: "POST",
      signal,
    });
    const body = (await response.json()) as AssetScan | DeepScanQueued;

    // 202: queued in the background, poll until it is done.
    if (response.status === 202 && "queued" in body) {
      return waitForDeepScan(assetId, body.task_id, signal);
    }

    return body as AssetScan;
  },

  getCredits: (signal?: AbortSignal) =>
    request<CreditsInfo>("/api/v1/credits", { signal }),

  getUsage: (signal?: AbortSignal) =>
    request<UsageInfo>("/api/v1/usage", { signal }),

  getMatchSummary: (signal?: AbortSignal) =>
    request<MatchSummary>("/api/v1/matches/summary", { signal }),

  listMatches: (
    reviewStatus?: MatchRecord["review_status"],
    skip = 0,
    limit = 100,
    signal?: AbortSignal,
  ) => {
    const params = new URLSearchParams();

    if (reviewStatus) {
      params.set("review_status", reviewStatus);
    }

    params.set("skip", String(skip));
    params.set("limit", String(limit));

    return request<MatchRecord[]>(
      `/api/v1/matches?${params.toString()}`,
      { signal },
    );
  },

  updateMatch: (
    matchId: number,
    update: MatchRecordUpdate,
    signal?: AbortSignal,
  ) =>
    request<MatchRecord>(`/api/v1/matches/${matchId}`, {
      method: "PATCH",
      body: JSON.stringify(update),
      signal,
    }),

  deleteMatches: (ids: number[], signal?: AbortSignal) =>
    request<{ deleted: number }>("/api/v1/matches/delete", {
      method: "POST",
      body: JSON.stringify({ ids }),
      signal,
    }),

  setMatchFeedback: (
    matchId: number,
    verdict: MatchVerdict,
    signal?: AbortSignal,
  ) =>
    request<{ match_id: number; verdict: MatchVerdict }>(
      `/api/v1/matches/${matchId}/feedback`,
      {
        method: "PUT",
        body: JSON.stringify({ verdict }),
        signal,
      },
    ),

  clearMatchFeedback: (matchId: number, signal?: AbortSignal) =>
    request<void>(`/api/v1/matches/${matchId}/feedback`, {
      method: "DELETE",
      signal,
    }),

  sendFeedback: (
    feedback: FeedbackSubmission,
    signal?: AbortSignal,
  ) =>
    request<{ id: number; credits_granted?: number }>("/api/v1/feedback", {
      method: "POST",
      body: JSON.stringify(feedback),
      signal,
    }),

  sendVerification: () =>
    request<{ message: string }>("/api/v1/auth/send-verification", {
      method: "POST",
    }),

  verifyEmail: (token: string) =>
    request<{ message: string }>("/api/v1/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  admin: {
    me: (signal?: AbortSignal) =>
      request<{ email: string }>("/api/v1/admin/me", { signal }),

    overview: (signal?: AbortSignal) =>
      request<AdminOverview>("/api/v1/admin/overview", { signal }),

    users: (params: AdminUserFilters, signal?: AbortSignal) =>
      request<AdminPage<AdminUserRow>>(
        `/api/v1/admin/users?${new URLSearchParams({
          ...(params.q ? { q: params.q } : {}),
          ...(params.plan ? { plan: params.plan } : {}),
          ...(params.subscription
            ? { subscription: params.subscription }
            : {}),
          ...(params.paid ? { paid: params.paid } : {}),
          offset: String(params.offset ?? 0),
          limit: "50",
        })}`,
        { signal },
      ),

    user: (userId: number, signal?: AbortSignal) =>
      request<AdminUserDetail>(`/api/v1/admin/users/${userId}`, { signal }),

    feedback: (
      params: { kind?: string; offset?: number },
      signal?: AbortSignal,
    ) =>
      request<AdminPage<AdminFeedbackRow>>(
        `/api/v1/admin/feedback?${new URLSearchParams({
          ...(params.kind ? { kind: params.kind } : {}),
          offset: String(params.offset ?? 0),
          limit: "50",
        })}`,
        { signal },
      ),

    events: (
      params: { q?: string; event_type?: string; offset?: number },
      signal?: AbortSignal,
    ) =>
      request<AdminPage<AdminEvent>>(
        `/api/v1/admin/events?${new URLSearchParams({
          ...(params.q ? { q: params.q } : {}),
          ...(params.event_type ? { event_type: params.event_type } : {}),
          offset: String(params.offset ?? 0),
          limit: "100",
        })}`,
        { signal },
      ),

    act: (userId: number, action: string, body: object = {}) =>
      request<{ ok: true }>(`/api/v1/admin/users/${userId}/${action}`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
  },
};
