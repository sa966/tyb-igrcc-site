import axios, {
  AxiosError,
  type AxiosInstance,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from "axios";
import { appConfig } from "@tyb/config";
import type {
  Account,
  AccountStatistics,
  ApiResponse,
  Booking,
  BookingPlayer,
  BookingSettings,
  BookTeeTimePayload,
  BookTeeTimeResult,
  ApplyClosurePayload,
  ApplyClosureResult,
  BookingCancellationQuote,
  CancelBookingOptions,
  CancelBookingResult,
  TeeTimeQuote,
  LoginRequest,
  Paginated,
  PaymentConfirmation,
  MembershipStanding,
  HandicapChangeRequest,
  Profile,
  ProfileUpdate,
  RegisterRequest,
  Round,
  RoundInvitation,
  RoundScoreEntry,
  RoundScorecard,
  RoundWithScores,
  Scoreboard,
  ScoreRecordRequest,
  StarterBooking,
  StarterBookPayload,
  StarterBookResult,
  SystemSettings,
  TeeTimeSlot,
  TeeTimeFlightPlayer,
  WeeklySchedule,
  TokenPair,
  Tournament,
  TournamentRegistration,
  TournamentRound,
  TournamentScoringDashboard,
  TournamentScoringScope,
  TournamentScoreEventsPage,
  MyTournamentRegistration,
  JoinableTournament,
  AppNotification,
  BookingReminder,
  ClubNews,
  ClubNewsRsvpSummary,
  CreateBookingReminderPayload,
  NotificationPreferences,
  NotificationPreferencesUpdate,
  RegisterDeviceTokenPayload,
  UnregisterDeviceTokenPayload,
  MembershipMember,
  MembershipDetails,
  MembershipCheckout,
  MembershipPaymentConfirmation,
  AccountAchievements,
  Wallet,
  WalletTransaction,
  WalletTopupResult,
  ActivationStartResult,
  ActivationVerifyResult,
  MembershipClaimResult,
  ProfileCompletionStatus,
  ProfileEmailStartResult,
  AccountDeletionStatus,
  AccountDeletionRequestResult,
  AccountDeletionConfirmInput,
  AccountDeletionConfirmResult,
} from "@tyb/schema";

/* ------------------------------------------------------------------ */
/* Token storage abstraction (platform-agnostic)                       */
/* ------------------------------------------------------------------ */

export interface TokenStore {
  getAccessToken(): Promise<string | null>;
  getRefreshToken(): Promise<string | null>;
  setTokens(tokens: TokenPair): Promise<void>;
  clear(): Promise<void>;
}

/** In-memory fallback (used by tests / web). */
export class MemoryTokenStore implements TokenStore {
  private access: string | null = null;
  private refresh: string | null = null;

  async getAccessToken() {
    return this.access;
  }
  async getRefreshToken() {
    return this.refresh;
  }
  async setTokens(tokens: TokenPair) {
    this.access = tokens.access_token;
    this.refresh = tokens.refresh_token;
  }
  async clear() {
    this.access = null;
    this.refresh = null;
  }
}

/** Club-local (Africa/Lagos, WAT = UTC+1 all year, no DST) calendar date as
 *  YYYY-MM-DD. A fixed offset rather than Intl timeZone support, which isn't
 *  guaranteed on every JS engine the client runs in. */
const CLUB_UTC_OFFSET_MS = 60 * 60 * 1000;
export function clubTodayISO(now: Date = new Date()): string {
  return new Date(now.getTime() + CLUB_UTC_OFFSET_MS).toISOString().slice(0, 10);
}

/** `GET /accounts/me` nests the latest membership record under
 *  `membership` ({status, membership_number, end_date, plan: {name}});
 *  screens read flat fields. Paid-up and in date = active; a record that
 *  ran out (status expired, or active/paid past its end date) = expired;
 *  anything else (none, new/unpaid, cancelled, suspended) = none. */
function toProfile(
  raw: Profile & { membership?: Record<string, unknown> | null; profile_image_url?: string | null },
): Profile {
  const m = raw.membership && typeof raw.membership === "object" ? raw.membership : null;
  const status = String(m?.status ?? "").toLowerCase();
  const endDate = typeof m?.end_date === "string" ? m.end_date : null;
  const startDate = typeof m?.start_date === "string" ? m.start_date : null;
  // Membership end dates are club-local calendar dates; compare against
  // "today" in Lagos (WAT, UTC+1, no DST), not the device's or UTC's date.
  const today = clubTodayISO();
  const pastEnd = endDate != null && endDate < today;
  const currentStatus = status === "active" || status === "paid" || status === "new";
  const active = raw.has_active_membership ?? (currentStatus && !pastEnd && (startDate == null || startDate <= today));
  const standing: MembershipStanding = active ? "active" : status === "expired" || (currentStatus && pastEnd) ? "expired" : "none";
  const plan = m?.plan && typeof m.plan === "object" ? (m.plan as { name?: unknown }).name : undefined;
  return {
    ...raw,
    membership_number: raw.membership_number ?? (typeof m?.membership_number === "string" ? m.membership_number : undefined),
    membership_status: raw.membership_status ?? (status || undefined),
    membership_plan: raw.membership_plan ?? (typeof plan === "string" ? plan : undefined),
    has_active_membership: active,
    membership_standing: standing,
    // The API sends profile_image_url; screens render avatar_url.
    avatar_url: raw.avatar_url ?? raw.profile_image_url ?? undefined,
  };
}

/** Normalize a membership record into the shared Account shape. */
export interface DeskCode {
  issued: boolean;
  reason?: string | null;
  code?: string | null;
  tybid?: string | null;
  name?: string | null;
  expires_at?: string | null;
}

function toAccount(m: MembershipMember): Account {
  return {
    id: m.account_id ?? m.id,
    account_type: "member",
    first_name: m.first_name,
    last_name: m.last_name,
    username: m.username,
    email: m.email,
    handicap: m.handicap,
    membership_number: m.membership_number,
    avatar_url: m.profile_image_url,
    total_rounds: m.total_rounds,
    is_guest: m.is_guest,
    has_active_membership: m.display_status === "Active",
  };
}

/** True when a request failed only because the signed-in account has no
 *  (verified) email — the payment endpoints refuse with a 400 carrying code
 *  EMAIL_REQUIRED or one of their legacy "email is required" messages. */
export /** The API couldn't be reached: proxy 502/503/504, or no response at all
 *  (connection refused / reset). Not a client-side timeout of a slow call. */
function isServerUnavailable(error: AxiosError): boolean {
  const status = error.response?.status;
  if (status === 502 || status === 503 || status === 504) return true;
  return !error.response && (error.code === "ECONNREFUSED" || error.code === "ECONNRESET" || error.code === "ERR_NETWORK");
}

const UNAVAILABLE_RETRY_DELAYS_MS = [1500, 2500, 4000, 5000, 6000];

const UNAVAILABLE_MESSAGE = "The club's server is briefly unavailable. Please try again in a moment.";

/** Never surface a proxy's HTML error page: give the screens a normal API-style
 *  error body instead. */
function friendlyUnavailableError(error: AxiosError): AxiosError {
  if (error.response) {
    error.response.data = { message: UNAVAILABLE_MESSAGE, code: "server_unavailable" };
  }
  error.message = UNAVAILABLE_MESSAGE;
  return error;
}

function isEmailRequiredError(error: unknown): boolean {
  const res = (error as AxiosError | null)?.response;
  if (!res || res.status !== 400) return false;
  const data = res.data as Record<string, unknown> | string | undefined;
  const body = typeof data === "object" && data ? data : {};
  const nested = typeof body.detail === "object" && body.detail ? (body.detail as Record<string, unknown>) : {};
  if (body.code === "EMAIL_REQUIRED" || nested.code === "EMAIL_REQUIRED") return true;
  const message = String(
    (typeof data === "string" ? data : body.message ?? nested.message ?? body.detail) ?? "",
  ).toLowerCase();
  // Someone else's missing email (e.g. an invited guest) isn't ours to fix.
  if (message.includes("guest")) return false;
  return /account email is required|valid account with email required/.test(message);
}

/* ------------------------------------------------------------------ */
/* Client                                                              */
/* ------------------------------------------------------------------ */

export interface TYBClientOptions {
  /** Called once the refresh endpoint has definitively rejected the stored
   *  refresh token (401/403) and the stored tokens have been cleared — i.e.
   *  the session is over and the user must sign in again. Never called for
   *  transient failures (offline, timeout, 429, 5xx). */
  onSessionExpired?: () => void;
}

export class TYBClient {
  readonly http: AxiosInstance;
  readonly baseUrl: string;
  private readonly sessionExpiredListeners = new Set<() => void>();
  private refreshInFlight: Promise<string | null> | null = null;
  /** See setEmailRequiredHandler. */
  private emailRequiredHandler: (() => Promise<boolean>) | null = null;

  constructor(
    private readonly store: TokenStore = new MemoryTokenStore(),
    baseUrl: string = appConfig.apiUrl,
    options: TYBClientOptions = {},
  ) {
    if (options.onSessionExpired) this.sessionExpiredListeners.add(options.onSessionExpired);
    this.baseUrl = baseUrl;
    this.http = axios.create({
      baseURL: `${baseUrl}/api/v1`,
      timeout: 30_000,
      headers: { "X-Platform-Type": "mobile" },
    });

    this.http.interceptors.request.use(async (config) => {
      const token = await this.store.getAccessToken();
      if (token && !config.headers.Authorization) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    });

    // One-shot refresh-on-401. Tokens are only cleared when the refresh
    // endpoint itself rejects the refresh token (see refreshToken); a
    // transient refresh failure just fails the original request.
    this.http.interceptors.response.use(
      (res) => res,
      async (error: AxiosError) => {
        const original = error.config as
          | (InternalAxiosRequestConfig & { _retried?: boolean; _emailRetried?: boolean })
          | undefined;
        // Paying without a verified email: let the app collect + verify one,
        // then replay the request once (the API refuses before any side
        // effects, so the replay is safe).
        if (original && !original._emailRetried && this.emailRequiredHandler && isEmailRequiredError(error)) {
          original._emailRetried = true;
          const resolved = await this.emailRequiredHandler().catch(() => false);
          if (resolved) return this.http(original);
          throw error;
        }
        // Server briefly unreachable (a deploy restarting the API makes the
        // proxy answer 502/503 for a few seconds): retry with backoff.
        // 502/503 mean the request never reached the API, so any method is
        // safe to replay; a 504 may have, so only reads retry on it.
        if (original && isServerUnavailable(error)) {
          const attempt = (original as { _unavailableRetries?: number })._unavailableRetries ?? 0;
          const method = (original.method ?? "get").toLowerCase();
          const replayable = error.response?.status !== 504 || method === "get" || method === "head";
          // ~19s in total: an API redeploy takes about that long to come back.
          if (replayable && attempt < UNAVAILABLE_RETRY_DELAYS_MS.length) {
            (original as { _unavailableRetries?: number })._unavailableRetries = attempt + 1;
            await new Promise((resolve) => setTimeout(resolve, UNAVAILABLE_RETRY_DELAYS_MS[attempt]));
            return this.http(original);
          }
          throw friendlyUnavailableError(error);
        }
        if (!original || original._retried) throw error;
        if (error.response?.status !== 401) throw error;

        original._retried = true;
        const token = await this.refreshToken();

        if (token) {
          original.headers.Authorization = `Bearer ${token}`;
          return this.http(original);
        }
        throw error;
      },
    );
  }

  /** Register the UI that collects and verifies an email when a payment is
   *  refused for lack of one. Resolve true once the email is verified (the
   *  failed request is then retried), false if the user backed out.
   *  Returns an unregister function. */
  setEmailRequiredHandler(handler: (() => Promise<boolean>) | null): () => void {
    this.emailRequiredHandler = handler;
    return () => {
      if (this.emailRequiredHandler === handler) this.emailRequiredHandler = null;
    };
  }

  /** Subscribe to session expiry (refresh token rejected by the server).
   *  Returns an unsubscribe function. */
  onSessionExpired(listener: () => void): () => void {
    this.sessionExpiredListeners.add(listener);
    return () => {
      this.sessionExpiredListeners.delete(listener);
    };
  }

  private emitSessionExpired() {
    for (const listener of [...this.sessionExpiredListeners]) {
      try {
        listener();
      } catch {
        // a listener failure must not break the request pipeline
      }
    }
  }

  private unwrap<T>(res: { data: ApiResponse<T> | T }): T {
    const data = res.data as ApiResponse<T>;
    if (data && typeof data === "object" && "data" in data) return data.data;
    // oguild's Ok() drops `data` when it's empty ([] / {}), leaving a bare
    // {status_code, message} envelope. Never hand that to callers as the
    // payload (a screen doing `list.find(...)` would crash).
    if (data && typeof data === "object" && "status_code" in data && "message" in data) {
      return undefined as T;
    }
    return res.data as T;
  }

  /** Exchange the stored refresh token for a new pair. Concurrent callers
   *  share one in-flight request. Resolves to the new access token, or null
   *  when no refresh happened. Stored tokens are cleared (and
   *  `onSessionExpired` fires) only when the refresh endpoint answers
   *  401/403; network errors, timeouts, 429 and 5xx keep the tokens so the
   *  session survives a flaky connection. */
  refreshToken(): Promise<string | null> {
    this.refreshInFlight ??= this.doRefresh().finally(() => {
      this.refreshInFlight = null;
    });
    return this.refreshInFlight;
  }

  private async doRefresh(): Promise<string | null> {
    const refresh = await this.store.getRefreshToken();
    if (!refresh) return null;
    try {
      const res = await axios.post<ApiResponse<TokenPair>>(
        `${this.baseUrl}/api/v1/auth/refresh/`,
        { refresh_token: refresh },
        { timeout: 30_000 },
      );
      const tokens = this.unwrap(res);
      if (!tokens?.access_token) return null;
      await this.store.setTokens(tokens);
      return tokens.access_token;
    } catch (e) {
      const status = (e as AxiosError)?.response?.status;
      if (status === 401 || status === 403) {
        await this.store.clear().catch(() => {});
        this.emitSessionExpired();
      }
      return null;
    }
  }

  /* ---------------------------- Auth ------------------------------ */

  async login(payload: LoginRequest) {
    const res = await this.http.post<ApiResponse<TokenPair>>("/auth/login/", payload);
    const tokens = this.unwrap(res);
    await this.store.setTokens(tokens);
    return tokens;
  }

  async register(payload: RegisterRequest) {
    const res = await this.http.post<ApiResponse<TokenPair>>("/auth/register/", payload);
    const tokens = this.unwrap(res);
    await this.store.setTokens(tokens);
    return tokens;
  }

  /** `accepted_terms: true` when the app showed the "By continuing you
   *  agree to…" line; the server stamps accepted_terms_at on sign-up. */
  async loginWithGoogle(idToken: string, opts?: { accepted_terms?: boolean }) {
    const res = await this.http.post<ApiResponse<TokenPair>>("/auth/google/login/", {
      id_token: idToken,
      ...(opts?.accepted_terms ? { accepted_terms: true } : {}),
    });
    const tokens = this.unwrap(res);
    await this.store.setTokens(tokens);
    return tokens;
  }

  async loginWithApple(payload: {
    id_token: string;
    email?: string;
    first_name?: string;
    last_name?: string;
    accepted_terms?: boolean;
  }) {
    const res = await this.http.post<ApiResponse<TokenPair>>("/auth/apple/login/", payload);
    const tokens = this.unwrap(res);
    await this.store.setTokens(tokens);
    return tokens;
  }

  async guestSignIn(invitationCode?: string) {
    const res = await this.http.post<ApiResponse<TokenPair>>("/auth/complete-guest-registration/", {
      invitation_code: invitationCode,
    });
    const tokens = this.unwrap(res);
    await this.store.setTokens(tokens);
    return tokens;
  }

  async forgotPassword(email: string) {
    const res = await this.http.post<ApiResponse<unknown>>("/auth/forgot-password/", { email });
    return this.unwrap(res);
  }

  /** The backend emails a 6-digit OTP (not a link) — this must match its
   *  exact body shape: {email, otp, new_password, confirm_new_password}. */
  async resetPassword(email: string, otp: string, newPassword: string) {
    const res = await this.http.post<ApiResponse<unknown>>("/auth/reset-password/", {
      email,
      otp,
      new_password: newPassword,
      confirm_new_password: newPassword,
    });
    return this.unwrap(res);
  }

  /* -------------------- First-time activation --------------------- */

  /** "First time here?" — always resolves the same way whether or not the
   *  TYBID exists; a code goes to the contact on file when it does. */
  startActivation = (tybid: string) =>
    this.post<ActivationStartResult>("/auth/activate/start/", { tybid });

  /** Pass `activation_id` from startActivation, or `tybid` when the member
   *  already has a code (e.g. one sent from the club desk). */
  verifyActivation = (input: { code: string; activation_id?: string; tybid?: string }) =>
    this.post<ActivationVerifyResult>("/auth/activate/verify/", input);

  /** Sets the first password and signs in. */
  async completeActivation(activationToken: string, password: string) {
    const res = await this.http.post<ApiResponse<TokenPair>>("/auth/activate/complete/", {
      activation_token: activationToken,
      password,
    });
    const tokens = this.unwrap(res);
    await this.store.setTokens(tokens);
    return tokens;
  }

  /* ------------------- Claim a club membership -------------------- */

  /** "I'm already a TYB member": link the club record behind a Membership ID
   *  to this account. Sends a code to the record's email, or queues the
   *  claim for staff when the record has none. */
  requestMembershipClaim = (tybid: string) =>
    this.post<MembershipClaimResult>("/accounts/profile/membership-sync/request-otp/", { tybid });

  /** Finishes a claim with the emailed code; may also come back "approval"
   *  when the club confirms links by hand. */
  verifyMembershipClaim = (tybid: string, otp: string) =>
    this.post<{ status?: "approval"; message?: string }>("/accounts/profile/membership-sync/verify-otp/", {
      tybid,
      otp,
    });

  /* ---------------------- Profile completion ---------------------- */

  getProfileCompletion = () => this.get<ProfileCompletionStatus>("/profile-completion/");

  startProfileEmail = (email: string) =>
    this.post<ProfileEmailStartResult>("/profile-completion/email/start/", { email });

  verifyProfileEmail = (email: string, code: string) =>
    this.post<ProfileCompletionStatus>("/profile-completion/email/verify/", { email, code });

  /** First-time handicap confirmation; `beginner` saves 54.0. */
  confirmProfileHandicap = (input: { handicap: number } | { beginner: true }) =>
    this.post<ProfileCompletionStatus>("/profile-completion/handicap/", input);

  snoozeProfileCompletion = () => this.post<ProfileCompletionStatus>("/profile-completion/snooze/", {});

  /* ---------------------- Account deletion ---------------------- */

  getAccountDeletionStatus = () => this.get<AccountDeletionStatus>("/account-deletion/status/");

  /** Emails a code to the verified email, or tells the app to ask for the password. */
  requestAccountDeletion = () =>
    this.post<AccountDeletionRequestResult>("/account-deletion/request/", {});

  /** Deactivates the account and revokes every session (this one included). */
  confirmAccountDeletion = (input: AccountDeletionConfirmInput) =>
    this.post<AccountDeletionConfirmResult>("/account-deletion/confirm/", input);

  async validateInvitationCode(code: string) {
    const res = await this.http.post<ApiResponse<unknown>>("/auth/validate-invitation-code/", {
      invitation_code: code,
    });
    return this.unwrap(res);
  }

  async logout() {
    try {
      await this.http.post<ApiResponse<unknown>>("/auth/logout/", {});
    } finally {
      await this.store.clear();
    }
  }

  /* -------------------------- Account ----------------------------- */

  me = async () => toProfile(await this.get<Profile>("/accounts/me"));
  getAccount = (id: string) => this.get<Account>(`/accounts/${id}`);
  getAccountStatistics = () => this.get<AccountStatistics>("/accounts/statistics/");
  /** Search members (name, TYBID, username or membership number). */
  searchAccounts = async (q: string, page = 1): Promise<Paginated<Account>> => {
    const res = await this.get<{ members?: MembershipMember[]; meta?: { total?: number } }>(
      `/memberships/search/?query=${encodeURIComponent(q)}&page=${page}`,
    );
    return {
      data: (res.members ?? []).map(toAccount),
      meta: {
        page,
        page_size: 20,
        total: res.meta?.total ?? (res.members ?? []).length,
        has_next: false,
        has_prev: page > 1,
      },
    };
  };

  /** Suggested members for inviting players into a round. */
  /** GET /memberships/accounts/ returns `{data: [...], meta: {...}}` — data
   *  is directly the member array, unlike /memberships/search/ which nests
   *  it as `{data: {members: [...], meta: {...}}}`. This used to assume the
   *  search/ shape here too, so `res.members` was always undefined on the
   *  plain array unwrap() actually returns — every "Suggested players" list
   *  was silently empty regardless of real seed data. */
  listMembers = async (page = 1, pageSize = 6): Promise<Account[]> => {
    const res = await this.get<MembershipMember[]>(
      `/memberships/accounts/?page=${page}&page_size=${pageSize}`,
    );
    return (Array.isArray(res) ? res : []).map(toAccount);
  };

  /** Edit your own name / username / phone (PATCH /accounts/me/). Returns
   *  the updated profile, normalised the same way as `me()`. */
  updateProfile = async (patch: ProfileUpdate) =>
    toProfile(
      await this.http
        .patch<ApiResponse<Profile>>("/accounts/me/", patch)
        .then((res) => this.unwrap(res)),
    );

  /** Upload your profile photo. `file` is a React Native file descriptor
   *  ({ uri, name, type }) — e.g. from expo-image-picker. */
  uploadAvatar = (
    file: { uri: string; name: string; type: string },
    onProgress?: (fraction: number) => void,
  ) => {
    const form = new FormData();
    form.append("file", file as unknown as Blob);
    return this.http
      .post<ApiResponse<{ profile_image_url: string }>>("/accounts/me/avatar/", form, {
        headers: { "Content-Type": "multipart/form-data" },
        transformRequest: (data) => data,
        onUploadProgress: (e) => {
          if (onProgress && e.total) onProgress(Math.min(1, e.loaded / e.total));
        },
      })
      .then((res) => this.unwrap(res));
  };

  getMyHandicapRequests = () => this.get<HandicapChangeRequest[]>("/accounts/me/handicap-requests/");

  requestHandicapChange = (requested_handicap: number, reason?: string) =>
    this.post<HandicapChangeRequest>("/accounts/me/handicap-requests/", { requested_handicap, reason });

  /** Full membership picture (plan, dues status by year, history) for an
   *  account — callers pass their own `profile.id` for "my membership".
   *  Note: this backend route has no self-only check, just standard auth. */
  getMembershipDetails = (accountId: string) =>
    this.get<MembershipDetails>(`/memberships/accounts/${accountId}/`);

  /** Start a one-off membership payment (Paystack) for `year` — next year
   *  renews from 1 November. Open `authorization_url`, then call
   *  `confirmMembershipPayment(membership_id)`. */
  subscribeToMembership = (membershipPlanId: string, year?: number, provider: "paystack" | "wallet" = "paystack") =>
    this.post<MembershipCheckout>("/memberships/subscribe/", {
      membership_plan_id: membershipPlanId,
      provider,
      ...(year ? { year } : {}),
    });

  confirmMembershipPayment = (membershipId: string) =>
    this.post<MembershipPaymentConfirmation>(`/memberships/${membershipId}/confirm-payment/`, {
      provider: "paystack",
    });

  /** Members matching `query` (name or membership number) for the 'pay for
   *  another member' picker. Name + membership number only. */
  searchMembers = (query: string) =>
    this.get<MemberSearchResult[]>(
      `/memberships/members/search/?q=${encodeURIComponent(query)}`,
    ).then((r) => (Array.isArray(r) ? r : []));
  // unwrap() returns undefined for an empty list (oguild drops an empty `data`),
  // so coerce to [] — callers do `.map` on this.

  /** Which years a member can be paid for: outstanding years when there are
   *  any, otherwise the current year. */
  getMemberPayOptions = (memberId: string) =>
    this.get<MemberPayOptions>(
      `/memberships/pay-for-member/options/?member_id=${encodeURIComponent(memberId)}`,
    );

  /** Start a Paystack payment covering another member's annual subscription for
   *  the chosen year(s). Open `authorization_url`, then `confirmPayForMember`. */
  payForMember = (beneficiaryAccountId: string, years: number[]) =>
    this.post<PayForMemberCheckout>("/memberships/pay-for-member/", {
      beneficiary_account_id: beneficiaryAccountId,
      years,
    });

  confirmPayForMember = (membershipId: string) =>
    this.post<PayForMemberConfirmation>("/memberships/pay-for-member/confirm/", {
      membership_id: membershipId,
    });

  /** Every achievement definition, flagged earned/locked for the signed-in
   *  account. */
  getAchievements = () => this.get<AccountAchievements>("/accounts/achievements/");

  /* ------------------------- Tee times ---------------------------- */

  /** Scoped to exactly this one day — passing only `start_date` to the
   *  backend matches it and every later date (it's a `>=` filter), which
   *  silently mixed later days' slots into whichever day's tab was open. */
  getTeeTimesForDate = (date: string) =>
    this.get<TeeTimeSlot[]>(`/tee_times/?start_date=${date}&end_date=${date}`);

  getTeeTime = (id: string) => this.get<TeeTimeSlot>(`/tee_times/${id}`);

  getWeeklySchedule = () => this.get<WeeklySchedule>("/tee_times/settings/schedule/");

  getBookingSettings = () => this.get<BookingSettings>("/tee_times/settings/booking/");

  async bookTeeTime(teeTimeId: string, payload: BookTeeTimePayload) {
    const res = await this.http.post<ApiResponse<BookTeeTimeResult>>(
      `/tee_times/${teeTimeId}/book/`,
      payload,
    );
    return this.unwrap(res);
  }

  /** `flight`: everyone booked on the booking's tee time, not just this booking. */
  getBookingPlayers = (bookingId: string, flight = false) =>
    this.get<BookingPlayer[]>(`/tee_times/bookings/${bookingId}/players/${flight ? "?flight=true" : ""}`);

  /** Who is already booked on this tee time (confirmed bookings) — shown on the
   *  booking screen so a golfer sees their flight. Coerced to [] (unwrap drops
   *  an empty list). */
  getTeeTimeFlight = (teeTimeId: string) =>
    this.get<TeeTimeFlightPlayer[]>(`/tee_times/${teeTimeId}/flight/`).then((r) =>
      Array.isArray(r) ? r : [],
    );

  /** `scope` defaults to the backend's own default ("upcoming") when
   *  omitted — pass "all" for anything that needs to show or look up past
   *  bookings too (history lists, booking detail lookups by id, receipts). */
  getMyBookings = (status?: string, scope?: "upcoming" | "past" | "all") => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (scope) params.set("scope", scope);
    const qs = params.toString();
    return this.get<Booking[]>(`/tee_times/bookings/${qs ? `?${qs}` : ""}`);
  };

  /** The golfer's bookings with a tee date of `fromDate` (YYYY-MM-DD) or
   *  later, earliest first — includes today's tee times that have already
   *  gone off, unlike the default "upcoming" scope. */
  getMyBookingsFrom = (fromDate: string) =>
    this.get<Booking[]>(`/tee_times/bookings/?scope=all&start_date=${encodeURIComponent(fromDate)}`);

  getStarterBookings = (params?: {
    identifier?: string;
    tee_date?: string;
    checked_in?: boolean;
  }) => {
    const q = new URLSearchParams();
    if (params?.identifier) q.set("identifier", params.identifier);
    if (params?.tee_date) q.set("tee_date", params.tee_date);
    if (params?.checked_in !== undefined) q.set("checked_in", String(params.checked_in));
    const qs = q.toString();
    return this.get<StarterBooking[]>(`/tee_times/starter/bookings/${qs ? `?${qs}` : ""}`);
  };

  /** `force` + `reason` (staff/admin only) override the check-in window
   *  (60 min before to 30 min after tee time). */
  starterCheckIn = (bookingId: string, notes?: string, override?: { force: boolean; reason: string }) =>
    this.post<StarterBooking>(`/tee_times/bookings/${bookingId}/starter/check-in/`, {
      notes,
      ...(override ? { force: override.force, reason: override.reason } : {}),
    });

  /** Charges a member-rate seat's difference to the booker's TYB wallet. */
  starterCollectDifference = (bookingId: string, payload: { position: number; note?: string }) =>
    this.post<{ amount: number }>(`/tee_times/bookings/${bookingId}/starter/collect-difference/`, payload);

  /** One-time sign-in code for a member with no email (staff/starter hand it over in person). */
  issueDeskCode = (accountId: string) =>
    this.post<DeskCode>(`/account-contacts/${accountId}/desk-code/`, {});

  starterBook = (teeTimeId: string, payload: StarterBookPayload) =>
    this.post<StarterBookResult>(`/tee_times/${teeTimeId}/starter/book/`, payload);

  cancelBooking = (id: string, reason?: string, options?: CancelBookingOptions) =>
    this.post<CancelBookingResult>(`/tee_times/bookings/${id}/cancel/`, {
      cancellation_reason: reason,
      ...(options ?? {}),
    });

  /** What cancelling a booking now would do (refund to wallet or not). */
  getBookingCancellation = (id: string) =>
    this.get<BookingCancellationQuote>(`/tee_times/bookings/${id}/cancellation/`);

  /** Per-seat price quote; `playerIds` are other named players' account ids.
   *  Staff/starters pass `accountId` to price it for that golfer as the booker. */
  getTeeTimeQuote = (teeTimeId: string, players: number, playerIds: string[] = [], accountId?: string) => {
    const q = new URLSearchParams({ players: String(players) });
    if (playerIds.length) q.set("player_ids", playerIds.join(","));
    if (accountId) q.set("account_id", accountId);
    return this.get<TeeTimeQuote>(`/tee_times/${teeTimeId}/quote/?${q.toString()}`);
  };

  /** Admin/staff: cancel + wallet-refund bookings on closed slots. */
  applyClosure = (payload: ApplyClosurePayload) =>
    this.post<ApplyClosureResult>("/tee_times/closures/apply/", payload);

  getActiveBooking = () => this.get<Booking | null>("/tee_times/bookings/active/?when=next");

  getBookingQrCode = (bookingId: string) =>
    this.get<{ booking_id: string; qr_code: string; payment_reference: string }>(
      `/tee_times/bookings/${bookingId}/qr-code/`,
    );

  /** Golfer left checkout unpaid: release the held seats now. The API
   *  confirms the booking instead if the payment did go through. */
  releaseBooking = (bookingId: string) =>
    this.post<{ released: boolean; booking_status: string }>(`/tee_times/bookings/${bookingId}/release/`);

  async confirmBookingPayment(bookingId: string, provider: string, receiptData?: Record<string, unknown>) {
    const res = await this.http.post<ApiResponse<PaymentConfirmation>>(
      `/tee_times/bookings/${bookingId}/confirm-payment/`,
      { provider, receipt_data: receiptData },
    );
    return this.unwrap(res);
  }

  /* --------------------------- Rounds ----------------------------- */

  // unwrap() always strips the {data, meta} envelope down to just `data`
  // (see unwrap() above), so this resolves to Round[] at runtime, not the
  // Paginated<Round> its endpoint's shape might suggest — meta is
  // unrecoverable through this helper.
  getRounds = (page = 1, pageSize = 20) =>
    this.get<Round[]>(`/rounds/?page=${page}&page_size=${pageSize}`);

  getRoundsAll = (params?: {
    id?: string;
    code?: string;
    is_complete?: boolean;
    type?: string;
    start_date?: string;
    end_date?: string;
  }) => {
    const q = new URLSearchParams({ scope: "all" });
    if (params?.id) q.set("id", params.id);
    if (params?.code) q.set("code", params.code);
    if (params?.is_complete !== undefined) q.set("is_complete", String(params.is_complete));
    if (params?.type) q.set("type", params.type);
    if (params?.start_date) q.set("start_date", params.start_date);
    if (params?.end_date) q.set("end_date", params.end_date);
    return this.get<Round[]>(`/rounds/?${q.toString()}`);
  };

  getRound = (id: string) => this.get<Round>(`/rounds/${id}`);

  getInvitations = () => this.get<RoundInvitation[]>("/rounds/invitations/");

  acceptInvitation = (roundId: string) => this.post<unknown>(`/rounds/${roundId}/accept/`, {});
  /** Join the round your tee-time flight is playing. */
  joinRound = (roundId: string) => this.post<unknown>(`/rounds/${roundId}/join/`, {});

  declineInvitation = (roundId: string) => this.post<unknown>(`/rounds/${roundId}/decline/`, {});

  /** Marks a participant "withdrawn" mid-round — they're no longer required
   *  to have a score on remaining holes, but scores they already entered
   *  stay. Callable by the participant themself, any other active
   *  participant of the round, or staff/admin. */
  withdrawParticipant = (roundId: string, accountId: string) =>
    this.post<unknown>(`/rounds/${roundId}/participants/${accountId}/withdraw/`, {});

  /** Adds an existing member to a live round (status "invited" — they get a
   *  round-invitation push/in-app notification and join when they accept). */
  addRoundParticipant = (roundId: string, accountId: string) =>
    this.post<unknown>(`/rounds/${roundId}/participants/`, { participants: [{ account_id: accountId }] });

  getRoundScorecard = (id: string) => this.get<RoundScorecard>(`/rounds/${id}/scorecard/`);

  getRoundWithScores = (id: string) => this.get<RoundWithScores>(`/rounds/${id}/scores/`);

  getRoundParticipants = (id: string) => this.get<Round["participants"]>(`/rounds/${id}/participants/`);

  /** The green fee isn't the inviting player's to set — the backend resolves
   *  it from the club's own payment settings, so this only ever sends the
   *  guest's email. */
  async inviteGuestToRound(roundId: string, email: string) {
    const res = await this.http.post<ApiResponse<{ round_id: string; email: string; account_id: string | null; green_fee_amount: number; status: string; is_new_guest: boolean }>>(
      `/rounds/${roundId}/invite-guest/`,
      { email },
    );
    return this.unwrap(res);
  }

  /** Golfers can only start a round on a confirmed tee-time booking they're
   *  part of — the backend takes the round's date/tee time from it and caps
   *  the party at its booked seats. */
  async createRound(payload: {
    name: string;
    hole_type: string;
    starting_hole: number;
    /** Omitted for a bookingless round (staff, or a player on staging). */
    tee_time_booking_id?: string;
    participants: { account_id: string }[];
    round_settings?: Record<string, unknown>;
  }) {
    const res = await this.http.post<ApiResponse<Round>>("/rounds/", payload);
    return this.unwrap(res);
  }

  /** Merges into the round's settings (PUT /rounds/{id}/) — unlike creation,
   *  this genuinely preserves arbitrary keys (existing ones are spread with
   *  the new ones on top), not just the backend's fixed allowlist. Needed
   *  for anything createRound()'s round_settings silently drops, e.g.
   *  tee_boxes, playing_handicaps, source.
   *
   *  `roundFields` are sent as top-level round columns (hole_type, which the
   *  backend maps to hole_count, starting_hole, etc.) alongside
   *  round_settings. */
  async updateRound(
    roundId: string,
    roundSettings: Record<string, unknown>,
    roundFields?: Record<string, unknown>,
  ) {
    const res = await this.http.put<ApiResponse<Round>>(`/rounds/${roundId}/`, {
      round_settings: roundSettings,
      ...(roundFields ?? {}),
    });
    return this.unwrap(res);
  }

  async recordScores(roundId: string, scores: RoundScoreEntry[], overrideLock = false) {
    const body: ScoreRecordRequest = { round_id: roundId, scores, override_lock: overrideLock };
    const res = await this.http.post<ApiResponse<unknown>>(`/rounds/${roundId}/scores/`, body);
    return this.unwrap(res);
  }

  completeRound = (id: string) => this.post<unknown>(`/rounds/${id}/complete/`, {});

  /* ------------------------ Tournaments --------------------------- */

  getTournaments = () => this.get<Tournament[]>("/tournaments/");
  getTournament = (id: string) => this.get<Tournament>(`/tournaments/${id}`);
  getScoreboard = (id: string) => this.get<Scoreboard>(`/tournaments/${id}/scoreboard/`);

  /** Rounds belonging to a tournament (`round_id` is the round used by score entry). */
  getTournamentRounds = (id: string) =>
    this.get<TournamentRound[]>(`/tournaments/${id}/rounds/`);

  /** My registrations, optionally filtered by role (`marshal`, `official`, `player`). */
  getMyTournamentRegistrations = (roles?: string[]) => {
    // Backend reads the singular `role` param, comma-separated (router.py:119).
    const qs = roles?.length ? `?role=${encodeURIComponent(roles.join(","))}` : "";
    return this.get<MyTournamentRegistration[]>(`/tournaments/my-registrations/${qs}`);
  };

  /**
   * Tournaments with registration open that I am allowed to enter. Membership
   * eligibility is resolved server-side; `alreadyRegistered` says whether to
   * show a join button at all.
   */
  getJoinableTournaments = () =>
    this.get<JoinableTournament[]>(`/tournaments/joinable/`);

  /**
   * Enter a tournament myself. Throws on ineligibility (403), a full field, or a
   * duplicate registration, so the caller should surface the message.
   */
  joinTournament = (id: string, role = "player") =>
    this.post<unknown>(`/tournaments/${id}/register/`, {
      registration_role: role,
    });

  /** Approved scoring scopes assigned to me for this tournament. */
  getMyScoringPermissions = (id: string) =>
    this.get<{
      tournament_id: string;
      account_id: string;
      registration_role?: string | null;
      scopes: TournamentScoringScope[];
    }>(`/tournaments/${id}/my-scoring-permissions/`);

  /**
   * Marshal/official scoring dashboard: the confirmed golfers I am permitted to
   * score for, already narrowed by my approved scopes. Throws 403 if I am not
   * a confirmed marshal/official registrant.
   */
  /** Lean one-call payload for the marshal score screen: scope, golfers,
   *  existing scores and hole pars. Shaped like the board/dashboard/scorecard
   *  the screen already consumes. */
  getMarshalScoringSheet = (tournamentId: string, roundId: string) =>
    this.get<{
      dashboard: TournamentScoringDashboard;
      board: RoundWithScores;
      holes: { hole_number: number; par: number }[];
    }>(`/tournaments/${tournamentId}/rounds/${roundId}/scoring-sheet/`);

  getTournamentScoringDashboard = (id: string) =>
    this.get<TournamentScoringDashboard>(`/tournaments/${id}/scoring-dashboard/`);

  /**
   * Incremental score-event feed. The API wraps events in an envelope
   * (`{ since_seq, next_seq, events }`) — it is not a bare array — so read
   * `events` and carry `next_seq` forward as the next `sinceSeq`.
   */
  getScoreEvents = (id: string, sinceSeq = 0, limit = 50) =>
    this.get<TournamentScoreEventsPage>(
      `/tournaments/${id}/score-events/?since_seq=${sinceSeq}&limit=${limit}`,
    );

  getTournamentLeaderboard = (id: string, params?: { round_number?: number; group_by?: string }) => {
    const qs = params
      ? new URLSearchParams(
          Object.entries(params)
            .filter(([, v]) => v !== undefined && v !== null)
            .map(([k, v]) => [k, String(v)]),
        ).toString()
      : "";
    return this.get<unknown>(`/tournaments/${id}/leaderboard/${qs ? `?${qs}` : ""}`);
  };

  async registerForTournament(id: string, role = "player") {
    const res = await this.http.post<ApiResponse<TournamentRegistration>>(
      `/tournaments/${id}/register/`,
      { role },
    );
    return this.unwrap(res);
  }

  async submitTournamentScore(
    tournamentId: string,
    roundId: string,
    scores: RoundScoreEntry[],
    overrideLock = false,
  ) {
    const res = await this.http.post<ApiResponse<unknown>>(
      `/tournaments/${tournamentId}/rounds/${roundId}/scores/entry/`,
      { scores, override_lock: overrideLock },
    );
    return this.unwrap(res);
  }

  /* -------------------------- Payments ---------------------------- */

  verifyPayment = (reference: string) =>
    this.post<unknown>(`/payments/verify/${reference}/`, { provider: "paystack" });

  paymentStatus = (reference: string) =>
    this.get<{ status: string }>(`/payments/reference/${reference}/status/`);

  /* --------------------------- Wallet ------------------------------ */

  getWallet = () => this.get<Wallet>("/payments/wallet/");

  /** Note: returns the bare array, not {data, meta} — the backend's OkList
   *  puts `data` and `meta` as sibling top-level fields, and unwrap() below
   *  only ever surfaces the inner `data`, so `meta`/pagination info isn't
   *  reachable through this client method (same as getRounds() above). */
  getWalletTransactions = (page = 1, pageSize = 20) =>
    this.get<WalletTransaction[]>(`/payments/wallet/transactions/?page=${page}&page_size=${pageSize}`);

  topUpWallet = (amount: number) =>
    this.post<WalletTopupResult>("/payments/wallet/topup/", { amount });

  /* ------------------------ Notifications ------------------------- */

  getNotifications = (page = 1) => this.get<AppNotification[]>(`/notifications/?page=${page}`);
  markNotificationRead = (id: string) => this.post<unknown>(`/notifications/${id}/read/`, {});
  unreadCount = async () => (await this.get<{ count: number }>("/notifications/unread-count")).count;
  getNotification = (id: string) => this.get<AppNotification>(`/notifications/${id}/`);
  markAllNotificationsRead = () => this.post<unknown>("/notifications/read-all/", {});

  getNotificationPreferences = () => this.get<NotificationPreferences>("/notifications/preferences/");
  updateNotificationPreferences = (prefs: NotificationPreferencesUpdate) =>
    this.http
      .put<ApiResponse<NotificationPreferences>>("/notifications/preferences/", prefs)
      .then((res) => this.unwrap(res));

  getBookingReminders = () => this.get<BookingReminder[]>("/notifications/booking-reminders/");
  createBookingReminder = (payload: CreateBookingReminderPayload) =>
    this.post<BookingReminder>("/notifications/booking-reminders/", payload);
  deleteBookingReminder = (id: string) =>
    this.http.delete(`/notifications/booking-reminders/${id}/`).then(() => undefined);

  /* --------------------------- Club news -------------------------- */

  /** Bare array (OkList `meta` is dropped by unwrap, like getNotifications). */
  getClubNews = (page = 1, pageSize = 20) =>
    this.get<ClubNews[]>(`/club-news/?page=${page}&page_size=${pageSize}`);
  getClubNewsItem = (id: string) => this.get<ClubNews>(`/club-news/${id}/`);
  /** Live urgent posts (Home banner). */
  getUrgentClubNews = () => this.get<ClubNews[]>("/club-news/urgent/");
  /** RSVP "going" to an event post; returns the fresh summary. 409 when full. */
  rsvpClubNewsEvent = (id: string) => this.post<ClubNewsRsvpSummary>(`/club-news/${id}/rsvp/`, {});
  cancelClubNewsRsvp = (id: string) =>
    this.http
      .delete<ApiResponse<ClubNewsRsvpSummary>>(`/club-news/${id}/rsvp/`)
      .then((res) => this.unwrap(res));

  registerDeviceToken = (payload: RegisterDeviceTokenPayload) =>
    this.post<unknown>("/notifications/device-tokens/register/", payload);

  unregisterDeviceToken = (payload: UnregisterDeviceTokenPayload) =>
    this.post<unknown>("/notifications/device-tokens/unregister/", payload);

  /* --------------------------- Settings --------------------------- */

  getSystemSettings = () => this.get<SystemSettings>("/settings");

  /* --------------------------- Helpers ---------------------------- */

  private get<T>(url: string, config?: AxiosRequestConfig) {
    return this.http.get<ApiResponse<T>>(url, config).then((res) => this.unwrap(res));
  }

  private post<T>(url: string, body?: unknown, config?: AxiosRequestConfig) {
    return this.http.post<ApiResponse<T>>(url, body, config).then((res) => this.unwrap(res));
  }
}

/* ------------------------------------------------------------------ */
/* Singleton                                                            */
/* ------------------------------------------------------------------ */

let _client: TYBClient | null = null;

/** Get the app-wide client. Call `configureClient(store)` once at boot. */
export function configureClient(store: TokenStore, baseUrl?: string, options?: TYBClientOptions): TYBClient {
  _client = new TYBClient(store, baseUrl, options);
  return _client;
}

export function getClient(): TYBClient {
  if (!_client) _client = new TYBClient();
  return _client;
}

export interface MemberSearchResult {
  account_id: string;
  name: string;
  membership_number: string | null;
}

export interface MemberPayOptions {
  beneficiary: { account_id: string; name: string; membership_number: string | null };
  plan: { id: string; name: string } | null;
  annual_fee: number | null;
  currency: string;
  payable_years: number[];
  outstanding_years: number[];
  default_year: number | null;
  can_pay: boolean;
  reason: string | null;
}

export interface PayForMemberCheckout {
  authorization_url?: string;
  payment_id?: string;
  primary_membership_id: string | null;
  membership_ids: string[];
  total_amount: number;
  years: number[];
  beneficiary_account_id: string;
}

export interface PayForMemberConfirmation {
  status: string;
  years: number[];
  beneficiary_account_id: string;
}
