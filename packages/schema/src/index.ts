/**
 * TYB domain + API schema — shared types.
 *
 * Ported from the mobile prototype (`tyb-mobile-app/src/types`) and extended
 * with the FastAPI backend contracts used by `@tyb/api-client`.
 */

/* ------------------------------------------------------------------ */
/* App-level / prototype types                                         */
/* ------------------------------------------------------------------ */

export type HandicapGrade = "A" | "B" | "C" | "D" | "E";

export type WorkspaceId = "player" | "starter" | "marshal";

export type SyncState = "online" | "offline" | "syncing";

export type PaymentState = "pending" | "verifying" | "confirmed" | "failed";

export type SlotPeriod = "morning" | "afternoon" | "evening";

export interface Golfer {
  id: string;
  name: string;
  username: string;
  membershipNo?: string;
  avatar: string;
  grade: HandicapGrade;
  index: number;
  rounds: number;
  isGuest?: boolean;
  phone?: string;
  paid?: boolean;
  checkedIn?: boolean;
}

export interface TeeTime {
  id: string;
  time: string;
  period: SlotPeriod;
  course: string;
  holes: 9 | 18;
  capacity: number;
  booked: number;
  price: number;
}

export interface UpcomingTee {
  id: string;
  date: string;
  time: string;
  course: string;
  players: number;
  paid: boolean;
  checkedIn: boolean;
  queued?: boolean;
}

export interface RoundScore {
  golferId: string;
  name: string;
  grade: HandicapGrade;
  avatar: string;
  thru: number;
  today: number;
  total: number;
  holes: (number | null)[];
}

export interface ActiveRound {
  id: string;
  course: string;
  startedAt: string;
  hole: number;
  players: RoundScore[];
  queued?: boolean;
}

export interface RecentRound {
  id: string;
  date: string;
  course: string;
  score: number;
  toPar: number;
  points?: number;
}

export interface InvitedGame {
  id: string;
  host: string;
  hostAvatar: string;
  format: string;
  when: string;
  course: string;
}

export interface Transaction {
  id: string;
  reference: string;
  label: string;
  amount: number;
  date: string;
  status: "confirmed" | "pending" | "failed";
  direction: "debit" | "credit";
}

export interface Equipment {
  id: string;
  label: string;
  detail: string;
}

/* ------------------------------------------------------------------ */
/* Backend contract types                                              */
/* ------------------------------------------------------------------ */

export interface ApiResponse<T> {
  status_code: number;
  message: string;
  data: T;
}

export interface ApiMeta {
  page: number;
  page_size: number;
  total: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface Paginated<T> {
  data: T[];
  meta: ApiMeta;
}

/** Account / member */
export type AccountType = "member" | "guest" | "starter" | "marshal" | "staff" | "authority" | "admin";

export interface Account {
  id: string;
  account_type: AccountType;
  /** True when the account is a confirmed marshal/official in a live tournament. */
  is_tournament_scorer?: boolean;
  first_name?: string;
  last_name?: string;
  username?: string;
  email?: string;
  phone_number?: string;
  avatar_url?: string;
  tybid?: string;
  handicap?: number;
  total_rounds?: number;
  is_guest?: boolean;
  has_active_membership?: boolean;
  membership_number?: string;
  /** NULL when never recorded; women-only tee times need it. */
  gender?: Gender | null;
  created_at?: string;
}

export type Gender = "female" | "male";

/** Member record returned by the membership search/list endpoints. */
export interface MembershipMember {
  id: string;
  account_id?: string;
  /** Opaque public id; TYBIDs are not returned by public endpoints. */
  public_id?: string;
  first_name?: string;
  last_name?: string;
  username?: string;
  email?: string;
  handicap?: number;
  membership_number?: string;
  profile_image_url?: string;
  total_rounds?: number;
  display_status?: string | null;
  /** Whether this is a guest account. */
  is_guest?: boolean;
}

/** Where an account stands with club membership, derived from its latest
 *  membership record: subscribed and in date ("active"), had one that ran
 *  out ("expired"), or never subscribed / pending / cancelled ("none"). */
export type MembershipStanding = "active" | "expired" | "none";

export interface Profile extends Account {
  /** The person's permanent membership number (kept across years). */
  membership_number?: string;
  /** Opaque id used for this person on public pages. */
  public_id?: string;
  has_active_membership?: boolean;
  membership_status?: string;
  membership_plan?: string;
  membership_standing?: MembershipStanding;
  total_connections?: number;
  stats?: AccountStatistics;
}

/** Fields a player can change on their own profile (PATCH /accounts/me/).
 *  Handicap isn't one — see HandicapChangeRequest. */
export interface ProfileUpdate {
  first_name?: string;
  last_name?: string;
  username?: string;
  phone_number?: string;
  gender?: Gender;
}

export type HandicapChangeRequestStatus = "pending" | "approved" | "rejected";

/** A player's request for staff to change their handicap index. */
export interface HandicapChangeRequest {
  id: string;
  account_id: string;
  current_handicap: number | null;
  requested_handicap: number;
  reason: string | null;
  status: HandicapChangeRequestStatus;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  review_note?: string | null;
  created_at: string;
}

/** A club's configured plan tier, embedded per-membership-record by
 *  `GET /memberships/accounts/{account_id}/`. */
export interface MembershipPlanInfo {
  id?: string;
  membership_type?: string;
  plan_name?: string;
  duration_months?: number;
  description?: string;
  base_price?: number;
  discount_percentage?: number;
  final_price?: number;
  /** JSONB: the admin stores a key/value object; may be a string or list on older rows. */
  benefits?: unknown;
  restrictions?: string;
  is_active?: boolean;
}

/** One `account_memberships` row (a plan the account has held, current or
 *  past), as returned nested under `memberships` by
 *  `GET /memberships/accounts/{account_id}/`. */
export interface AccountMembershipRecord {
  id: string;
  account_id: string;
  membership_plan_id?: string;
  membership_number?: string;
  status?: string;
  /** "Active", "Upcoming (2027)" or "Expired (2025)" (a year that is over). */
  display_status?: string;
  /** Calendar year this row covers (memberships run 1 Jan - 31 Dec). */
  period_year?: number;
  /** Active today (status active and today within start..end). */
  is_current?: boolean;
  /** "joining" for the one-time joining fee row, "annual" for a yearly subscription. */
  fee_kind?: "joining" | "annual";
  /** The yearly subscription amount of this row's plan. */
  annual_amount?: number | string | null;
  start_date?: string;
  end_date?: string;
  joined_date?: string;
  created_at?: string;
  payment_id?: string;
  payment?: Record<string, unknown> | null;
  plan: MembershipPlanInfo;
}

/** `GET /memberships/accounts/{account_id}/` response — the signed-in
 *  golfer's own full membership picture: every plan they've held (current
 *  first), and a year -> status map (`membershipStatus`, e.g.
 *  `{"2026": "active", "2025": "unpaid"}`) used for the dues-status row. */
export interface MembershipDetails {
  account: Account & { joinedDate?: string; handicap?: number };
  memberships: AccountMembershipRecord[];
  /** Row that is active today, if any (a renewal for next year may be first). */
  current_membership_id?: string | null;
  display_status?: string | null;
  total_memberships: number;
  active_memberships: number;
  membershipStatus: Record<string, string>;
  /** Renewing for next year (opens 1 November; a one-off payment). */
  renewal?: MembershipRenewal;
}

/** `renewal` block of `GET /memberships/accounts/{account_id}/`.
 *  status: "renewed" (next year already paid), "pending" (a next-year
 *  checkout awaits confirmation), "available" (open, can pay now),
 *  "not_open" (before 1 Nov), "not_member" (no membership in force today),
 *  "unavailable" (open, but the current plan is no longer sold). */
export interface MembershipRenewal {
  year: number;
  window_open: boolean;
  /** ISO date renewal opens (1 November this year). */
  opens_on: string;
  status: "renewed" | "pending" | "available" | "not_open" | "not_member" | "unavailable";
  can_renew: boolean;
  plan_id?: string | null;
  plan_name?: string | null;
  amount?: number | string | null;
  renewed_membership_id?: string | null;
  /** End date of the row that covers next year (may be before 31 Dec on older memberships). */
  renewed_until?: string | null;
  pending_membership_id?: string | null;
  /** The current membership came from a legacy Apple subscription. */
  legacy_apple?: boolean;
  /** False while the club has annual subscription payments switched off. */
  payments_enabled?: boolean;
  /** The club's deadline for paying the annual subscription (ISO date), while it still has to be paid. */
  deadline?: string | null;
  deadline_label?: string | null;
  days_left?: number | null;
  deadline_passed?: boolean | null;
  /** The admin's message with the year and deadline filled in. */
  message?: string | null;
}

/** `POST /memberships/subscribe/` result (Paystack checkout to complete). */
export interface MembershipCheckout {
  membership_id: string;
  payment_id: string;
  payment_reference: string;
  authorization_url?: string | null;
  access_code?: string | null;
  total_amount: number;
  currency?: string;
  plan_name?: string;
  coverage_year: number;
  provider: string;
}

/** `POST /memberships/{id}/confirm-payment/` result. status "refunded"
 *  when the year was already covered (the payment went to the wallet). */
export interface MembershipPaymentConfirmation {
  status?: string;
  reason?: string;
  message?: string;
  membership?: Partial<AccountMembershipRecord> & Record<string, unknown>;
  payment?: Record<string, unknown>;
}

/** One row from `GET /accounts/achievements/` — a definition plus whether
 *  (and when) the current account has earned it. `icon_name` is a
 *  lucide-react-native component name (e.g. "Flag", "Trophy"). */
export interface Achievement {
  id: string;
  key: string;
  name: string;
  description?: string;
  icon_name?: string;
  category?: string;
  earned: boolean;
  earned_at?: string;
  /** Earned only: unguessable code behind the public share/verify link. */
  share_code?: string | null;
  /** Earned only: public page verifying this achievement (`/a/{code}`). */
  share_url?: string | null;
  /** Earned only: QR of `share_url` as rows of "1" (dark) / "0" (light). */
  share_qr?: string[] | null;
}

export interface AccountAchievements {
  achievements: Achievement[];
  earned_count: number;
  total_count: number;
}

export interface AccountStatistics {
  account_id: string;
  total_rounds: number;
  average_score: number;
  best_score: number;
  worst_score: number;
  total_birdies: number;
  total_pars: number;
  total_bogeys: number;
  total_double_bogeys: number;
  total_triple_bogeys: number;
  last_updated?: string | null;
}

/* Auth */
export interface LoginRequest {
  /** Email, phone number or TYBID — the server works out which. */
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  invitation_code?: string;
  /** When the user ticked the terms/privacy/club rules consent (ISO). */
  accepted_terms_at?: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface AuthResponse extends ApiResponse<TokenPair> {
  data: TokenPair;
}

/* First-time activation (imported members: TYBID, no password yet) */
export interface ActivationStartResult {
  /** Opaque — returned whether or not the TYBID exists. */
  activation_id: string;
  expires_in: number;
  message: string;
}

export interface ActivationVerifyResult {
  activation_token: string;
  expires_in: number;
  /** e.g. "j***@gmail.com" — only revealed once the code is verified. */
  masked_destination?: string;
}

/** POST /accounts/profile/membership-sync/request-otp/ — claiming a club
 *  membership. "otp": a code went to the club record's email (`destination`);
 *  "approval": the record has no email, so staff confirm it. */
export interface MembershipClaimResult {
  status: "otp" | "approval";
  message: string;
  destination?: string;
  request_id?: string;
}

/* Profile completion (GET /profile-completion/) */
export interface ProfileCompletionStatus {
  /** Only golfer accounts are prompted. */
  applicable: boolean;
  needs_email: boolean;
  needs_handicap: boolean;
  /** Gender not recorded (needed to book Ladies' morning). */
  needs_gender: boolean;
  gender?: Gender | null;
  /** Fields still to complete: "email" | "handicap" | "gender". */
  missing?: ("email" | "handicap" | "gender")[];
  email?: string | null;
  email_verified: boolean;
  handicap?: number | null;
  snoozed_until?: string | null;
}

export interface ProfileEmailStartResult {
  email: string;
  expires_in?: number;
  already_verified?: boolean;
  message?: string;
}

/* In-app account deletion (/account-deletion/) */
/** How the member confirms: code to their verified email, else password,
 *  else typing DELETE (social sign-in with no verified email). */
export type AccountDeletionMethod = "email_otp" | "password" | "confirm_text";

export interface AccountDeletionStatus {
  account_id: string;
  is_active: boolean;
  method: AccountDeletionMethod;
  /** Masked, only for email_otp. */
  email?: string | null;
  pending: boolean;
  deletion_requested_at?: string | null;
  anonymise_after?: string | null;
  retention_days: number;
}

export interface AccountDeletionRequestResult {
  method: AccountDeletionMethod;
  email?: string | null;
  expires_in: number;
  message: string;
}

export interface AccountDeletionConfirmInput {
  code?: string;
  password?: string;
  confirm?: string;
  reason?: string;
}

export interface AccountDeletionConfirmResult {
  account_id: string;
  deletion_requested_at: string;
  anonymise_after: string;
  retention_days: number;
  signed_out: boolean;
}

/* Desk-assisted contact updates (staff) */
export interface AccountContact {
  account_id: string;
  tybid?: string | null;
  email?: string | null;
  phone_number?: string | null;
  is_verified: boolean;
  is_activated: boolean;
  last_activation_sent_at?: string | null;
}

export interface AccountContactUpdateResult extends AccountContact {
  changed_fields: string[];
  activation: { sent: boolean; reason?: string | null; masked_destination?: string | null };
}

export interface AccountContactAuditEntry {
  id: string;
  account_id: string;
  field: "email" | "phone_number";
  old_value?: string | null;
  new_value?: string | null;
  changed_by?: string | null;
  changed_by_name?: string | null;
  changed_by_role?: string | null;
  reason: string;
  created_at: string;
}

/* Tee times & bookings */
export type Weekday = "monday" | "tuesday" | "wednesday" | "thursday" | "friday" | "saturday" | "sunday";

/** Which weekdays the course is open (set in admin tee-time settings) —
 *  `GET /tee_times/settings/schedule/`. A closed day can't be booked. */
export type WeeklySchedule = Record<Weekday, { is_open: boolean; closed_reason: string | null }>;

export interface TeeTimeSlot {
  id: string;
  /** tee_date (YYYY-MM-DD) */
  date: string;
  /** tee_time ("HH:MM:SS") */
  start_time: string;
  /** backend time_slot: morning | afternoon | evening */
  time_slot?: SlotPeriod;
  /** slot identity (e.g. "Kitty 3:00") */
  name?: string;
  duration_minutes?: number;
  /** max_players */
  capacity: number;
  /** current_players */
  booked: number;
  /** final_price — may be null when no price is configured */
  price?: number | null;
  /** Per-slot default charged to accounts with an active membership. Admin-configurable at tee-time generation/edit. */
  member_base_price?: number | null;
  /** Per-slot default charged to accounts without an active membership. Admin-configurable at tee-time generation/edit. */
  non_member_base_price?: number | null;
  is_available: boolean;
  /** Women-only slot (e.g. Thursday Ladies' morning). */
  women_only?: boolean;
  /** Label of the price band that priced this slot (e.g. "Ladies' morning"). */
  band_label?: string | null;
}

export type BookingStatus = "pending" | "confirmed" | "paid" | "success" | "cancelled";

export interface Booking {
  /** A round has already been created on this booking (one round per booking). */
  has_round?: boolean;
  /** The flight's round in progress on this tee time, if any (join it). */
  open_round_id?: string | null;
  id: string;
  booking_reference: string;
  account_id: string;
  tee_time_id: string;
  booking_date: string;
  players_count: number;
  total_price: number;
  /** backend column booking_status */
  booking_status: BookingStatus;
  payment_id?: string;
  qr_code?: string;
  starter_checked_in_at?: string | null;
  tee_date?: string;
  tee_time?: string;
  name?: string;
  time_slot?: SlotPeriod;
  cancellation_reason?: string | null;
  /** "payment_expiry" | "golfer" | "staff" | "closure" (null on old rows). */
  cancellation_source?: string | null;
  cancelled_at?: string | null;
  /** When an unpaid card booking's seat hold lapses (null when not held). */
  payment_expires_at?: string | null;
  /** Amount refunded to the golfer's wallet when the booking was cancelled. */
  refund_amount?: number | null;
  refunded_at?: string | null;
  /** Per-seat pricing snapshot taken when the booking was made. */
  price_breakdown?: TeeTimeQuote | null;
}

/** Identifies one other player on a booking beyond the booker: either an
 *  existing member (matched via search, by account_id) or a named guest. */
export type BookingPlayerInput =
  | { account_id: string; name?: never; email?: never }
  | { account_id?: never; name: string; email?: string };

export interface BookTeeTimePayload {
  players_count: number;
  special_requests?: string;
  provider?: string;
  callback_url?: string;
  /** Other players beyond the booker — up to `players_count - 1` entries. */
  players?: BookingPlayerInput[];
  /** Women-only slots: the booker confirms her guests / unnamed seats are women. */
  guests_confirmed_women?: boolean;
}

/** One row of a booking's player roster, as returned by
 *  `GET /tee_times/bookings/{id}/players/` — the booker plus anyone they
 *  identified by member search or guest name/email. */
export interface BookingPlayer {
  id: string;
  account_id?: string | null;
  is_primary: boolean;
  guest_name?: string | null;
  guest_email?: string | null;
  position: number;
  first_name?: string | null;
  last_name?: string | null;
  account_email?: string | null;
  profile_image_url?: string | null;
  /** Rate this player's seat was charged (from the booking's price breakdown). */
  price_tier?: "member" | "non_member" | "override" | null;
  price?: number | null;
}

/** One player already booked on a tee time, from
 *  `GET /tee_times/{id}/flight/` — shown on the booking screen so a golfer
 *  sees who they'd share the flight with. Active membership is independent
 *  of whether the player has an account on the app. */
export interface TeeTimeFlightPlayer {
  account_id?: string | null;
  name: string;
  membership_number?: string | null;
  /** Optional for older servers. */
  is_member?: boolean;
  /** Compatibility flag for older clients that label any non-member a guest. */
  is_guest: boolean;
  avatar_url?: string | null;
}

export interface BookTeeTimeResult {
  booking_id: string;
  payment_id: string;
  payment_reference: string;
  authorization_url?: string;
  access_code?: string;
  total_amount: number;
  currency: string;
  status: "pending" | "success" | "failed";
  split_code?: string;
  provider: string;
  /** Server-computed per-seat pricing that produced total_amount. */
  price_breakdown?: TeeTimeQuote;
  /** When the unpaid seat hold lapses (ISO 8601). */
  payment_expires_at?: string | null;
}

/** How one seat of a booking is priced. */
export type SeatPriceTier = "member" | "non_member" | "override";

export interface SeatPrice {
  position: number;
  /** booker = the paying golfer; player = a named account; guest = named
   *  non-account; unnamed = a seat with nobody identified yet. */
  kind: "booker" | "player" | "guest" | "unnamed";
  account_id?: string | null;
  name?: string | null;
  is_member?: boolean | null;
  price_tier: SeatPriceTier;
  price: number;
}

/** `GET /tee_times/{id}/quote/?players=N&player_ids=a,b` — exactly what
 *  booking will charge: member seats at the member price, guests/unnamed
 *  seats at the non-member price, per-golfer overrides on that golfer's seat. */
export interface TeeTimeQuote {
  tee_time_id?: string | null;
  tee_date?: string | null;
  players_count: number;
  currency: string;
  member_price?: number | null;
  non_member_price?: number | null;
  discount_percentage?: number;
  seats: SeatPrice[];
  member_seats: number;
  non_member_seats: number;
  override_seats: number;
  total: number;
  price_per_player: number;
  available_spots?: number;
  is_bookable?: boolean;
  cancellation_policy?: {
    free_cancellation_hours: number;
    refund_method: "wallet";
    text: string;
  };
  /** Minutes an unpaid card booking holds its seats before it expires. */
  payment_hold_minutes?: number;
  /** Club-local "YYYY-MM-DDTHH:MM" while this tee time isn't open for booking yet (48h ahead); null once open. */
  booking_opens_at?: string | null;
  women_only?: boolean;
  band_label?: string | null;
  /** Booker / named players who already hold a place in this tee time
   *  (a golfer can't be booked twice into the same slot); non-empty means
   *  is_bookable is false. */
  already_booked?: { account_id: string; name: string }[];
}

/** `GET /tee_times/bookings/{id}/cancellation/` — what cancelling now would do. */
export interface BookingCancellationQuote {
  booking_id: string;
  booking_status: string;
  can_cancel: boolean;
  blocked_reason?: "already_cancelled" | "checked_in" | "tee_time_passed" | null;
  staff_override_possible: boolean;
  is_paid: boolean;
  refund_eligible: boolean;
  refundable_amount: number;
  paid_amount: number;
  within_no_refund_window: boolean;
  hours_until_tee_time?: number | null;
  free_cancellation_hours: number;
  free_cancellation_deadline?: string | null;
  refund_method: "wallet";
  policy_text: string;
}

/** `POST /tee_times/bookings/{id}/cancel/` result. */
export interface CancelBookingResult {
  booking_id: string;
  status: "cancelled";
  refunded: boolean;
  refund_amount: number;
  refund_method?: "wallet" | null;
  wallet_balance?: number | null;
  payment_status?: string | null;
  within_no_refund_window: boolean;
  cancelled_by_staff: boolean;
  cancellation_reason?: string | null;
  message?: string;
}

export interface CancelBookingOptions {
  /** Golfer: cancel inside the no-refund window anyway. */
  accept_no_refund?: boolean;
  /** Staff/admin: grant (true) or withhold (false) a wallet refund. */
  refund_to_wallet?: boolean;
  /** Staff/admin: allow cancelling after check-in / after tee time. */
  override?: boolean;
}

/** `POST /tee_times/closures/apply/` (admin/staff). */
export interface ApplyClosurePayload {
  weekday?: Weekday;
  start_date?: string;
  end_date?: string;
  reason?: string;
}

export interface ApplyClosureResult {
  reason: string;
  tee_times_affected: number;
  tee_times_cancelled: number;
  bookings_cancelled: number;
  bookings_refunded: number;
  refunded_total: number;
  failures: { booking_id: string; error: string }[];
}

/* Starter desk */
export interface StarterBooking {
  id: string;
  tee_time_id: string;
  account_id: string;
  booking_reference: string;
  booking_date?: string;
  players_count: number;
  total_price: number;
  price_per_player?: number;
  booking_status: BookingStatus;
  payment_id?: string | null;
  starter_checked_in_at?: string | null;
  starter_checked_in_by?: string | null;
  starter_check_in_notes?: string | null;
  tee_date?: string;
  tee_time?: string;
  name?: string;
  category?: string;
  time_slot?: SlotPeriod;
  is_system_generated?: boolean;
  is_manual_override?: boolean;
  first_name?: string;
  last_name?: string;
  username?: string;
  email?: string;
  tybid?: string;
  phone_number?: string;
  payment_reference?: string | null;
  payment_status?: string | null;
  is_manual?: boolean;
  account_first_name?: string;
  account_last_name?: string;
  account_email?: string;
  account_username?: string;
  account_tybid?: string;
  account_phone_number?: string;
  is_payment_valid: boolean;
  is_eligible_for_check_in: boolean;
  eligibility_reasons: string[];
  is_manual_payment: boolean;
  is_starter_checked_in: boolean;
  /** Co-player seats charged at the member rate; the starter collects the
   *  difference if that member isn't the one playing. */
  member_priced_seats?: MemberPricedSeat[];
}

export interface MemberPricedSeat {
  position: number;
  account_id: string;
  member_name: string;
  member_price: number | null;
  non_member_price: number | null;
  difference: number | null;
  difference_collected: boolean;
}

export interface StarterPayment {
  id: string;
  reference: string;
  amount: number;
  currency?: string;
  method?: string;
  status?: string;
  is_manual?: boolean;
  created_at?: string;
}

export interface StarterBookAccount {
  id: string;
  first_name?: string;
  last_name?: string;
  username?: string;
  tybid?: string;
}

export interface StarterBookResult {
  booking: StarterBooking;
  payment?: StarterPayment;
  account?: StarterBookAccount;
  is_manual_payment: boolean;
}

export interface StarterBookPayload {
  account_id?: string;
  tybid?: string;
  email?: string;
  phone_number?: string;
  first_name?: string;
  last_name?: string;
  players_count: number;
  method?: string;
  amount?: number;
  notes?: string;
  special_requests?: string;
  auto_check_in?: boolean;
  check_in_notes?: string;
}

/* Rounds & scoring */
export type HoleType = "front_9" | "back_9" | "full_18";
export type RoundType = "regular" | "tournament";
export type ScoreEntryMode = "scattered" | "self_only" | "anyone";

export interface RoundParticipant {
  account_id: string;
  name?: string;
  avatar?: string;
  handicap?: number;
  tee_box_id?: string;
  starting_hole?: number;
}

export interface Round {
  id: string;
  name: string;
  code?: string;
  type: RoundType;
  hole_type: HoleType;
  hole_count: number;
  starting_hole: number;
  course_id?: string;
  start_date?: string;
  start_time?: string;
  is_complete: boolean;
  participants: RoundParticipant[];
  settings?: Record<string, unknown>;
  /** The round's settings JSONB as returned by the round detail/scores
   *  endpoints (`round_settings`), e.g. `score_entry_mode`. */
  round_settings?: Record<string, unknown>;
  created_at?: string;
  /** Sent by the rounds list endpoint, which omits `participants`. */
  player_count?: number;
}

/** A pending `round_participants` row for the signed-in golfer — the payload
 * of `GET /rounds/invitations/`, enriched server-side with the related round
 * and inviter account. */
export interface RoundInvitation {
  id: string;
  round_id: string;
  round?: {
    id: string;
    name: string;
    type?: string;
    start_date?: string;
    hole_type?: string;
    hole_count?: number;
    created_by_account?: { id: string; first_name?: string; last_name?: string; username?: string };
  };
  account_id: string;
  status: string;
  is_guest?: boolean;
  payment_required?: boolean;
  green_fee_amount?: number;
  joined_at?: string;
  created_at?: string;
}

export interface RoundScoreEntry {
  account_id: string;
  hole_number: number;
  strokes: number;
  expected_score_version?: number;
  reason?: string;
}

export interface ScoreRecordRequest {
  round_id: string;
  scores: RoundScoreEntry[];
  override_lock?: boolean;
}

/* Round scorecard & leaderboard */
export interface ScorecardHole {
  hole_number: number;
  par: number;
  stroke_index: number;
  metres_gents: number;
  metres_ladies: number;
}

export interface ScorecardTotalsGroup {
  metres_gents: number;
  metres_ladies: number;
  par: number;
}

export interface ScorecardParticipantScore {
  hole_number: number;
  strokes: number;
  net: number;
  par?: number;
  stroke_index?: number;
  strokes_received?: number;
  /** Stableford points on this hole: max(0, 2 + par - net). Net uses the
   *  round's playing handicap (gross when handicaps are off). */
  stableford_points?: number | null;
}

/** How a casual round is scored (`round_settings.scoring_format`). */
export type RoundScoringFormat = "stroke" | "stableford";

export type RoundParticipantStatus = "active" | "invited" | "declined" | "completed" | "withdrawn";

export interface ScorecardParticipant {
  account_id: string;
  name: string;
  first_name?: string;
  last_name?: string;
  username?: string;
  avatar_url?: string;
  profile_image_url?: string;
  handicap?: number;
  playing_hcp?: number;
  tee_box_name?: string;
  tee_box_color?: string;
  gross: number;
  net: number;
  /** Sum of the per-hole Stableford points over the holes played. */
  stableford_total?: number;
  scores: ScorecardParticipantScore[];
  /** "withdrawn" means they left mid-round or were never actually present —
   *  their existing scores stay, but they're no longer required to have one
   *  on remaining holes. */
  status?: RoundParticipantStatus;
}

export interface RoundScorecard {
  competition: string;
  /** Club course rating / slope shown in the scorecard footer. */
  course_rating?: number;
  slope_rating?: number;
  date?: string;
  hole_type: string;
  holes: ScorecardHole[];
  totals: {
    outs: ScorecardTotalsGroup;
    in: ScorecardTotalsGroup;
    tot: ScorecardTotalsGroup;
  };
  /** "stableford" rounds rank on points (highest first). */
  scoring_format?: RoundScoringFormat;
  participants: ScorecardParticipant[];
}

export interface RoundScoreParticipant extends ScorecardParticipant {
  position: number;
  /** Tournament draw: tee-off time, group position (Player 1-4) and group number. */
  tee_time?: string | null;
  draw_position?: number | null;
  draw_group?: number | null;
  /** "1", "T2" (shared), "WD", "DNF" or "-". */
  position_display: string;
  position_label?: string;
  countback_applied?: boolean;
  entry_status?: "active" | "withdrawn" | "dnf" | "not_started" | string;
  thru: number;
  thru_display: string;
  total_strokes: number;
  score_to_par: number;
  /** Net strokes relative to par over the holes played. */
  net_to_par?: number;
  today_gross: number;
  today_to_par: number;
}

export interface RoundWithScores extends Round {
  /** The tee-time booking the round is played on (players come from it). */
  tee_time_booking_id?: string | null;
  scoring_mode?: "gross" | "net";
  /** "stableford": participants are ranked on `stableford_total`, highest
   *  first (countback on points); otherwise stroke play on score to par. */
  scoring_format?: RoundScoringFormat;
  /** Set when the round belongs to a tournament: scores are entered by
   *  marshals / approved scorers only. */
  tournament_id?: string | null;
  player_count?: number;
  scorecard?: { holes: ScorecardHole[] };
  participants: RoundScoreParticipant[];
}

/* Tournaments */
export interface Tournament {
  id: string;
  name: string;
  description?: string;
  entry_fee: number;
  /** Member / non-member entry fees; null falls back to `entry_fee`. */
  entry_fee_member?: number | string | null;
  entry_fee_non_member?: number | string | null;
  /** What the signed-in viewer pays (member pricing judged on start_date). */
  your_entry_fee?: number;
  your_fee_tier?: "member" | "non_member";
  is_member_pricing?: boolean;
  /** Percent of the frozen handicap used for net scoring (default 100). */
  handicap_allowance?: number | string | null;
  min_participants: number;
  max_participants: number;
  // Backend statuses. "active" is a legacy alias for "in_progress" (accepted on
  // input, mapped on create); keep it so older comparisons still type-check.
  status:
    | "draft"
    | "open_registration"
    | "registration_closed"
    | "in_progress"
    | "completed"
    | "cancelled"
    | "active";
  registration_starts_at?: string;
  registration_ends_at?: string;
  /**
   * Tournament window. The list/detail routes return snake_case `start_date`/
   * `end_date` (see `repository.get_tournament_with_counts`); the management
   * schemas use `startDate`/`endDate`. `starts_at`/`ends_at` are kept for
   * older clients. Prefer `start_date ?? starts_at` when rendering.
   */
  start_date?: string;
  end_date?: string;
  starts_at?: string;
  ends_at?: string;
  tournament_type?: string;
  format?: string;
  holes_per_round?: number;
  number_of_rounds?: number;
  currency?: string;
  is_active?: boolean;
  is_public?: boolean;
  total_participants?: number;
  approved_participants?: number;
  scoreboard_url?: string;
}

export interface TournamentRegistration {
  id: string;
  tournament_id: string;
  account_id: string;
  role: "player" | "marshal" | "official";
  status: "confirmed" | "pending" | "cancelled" | "waitlisted";
}

/** One row of a tournament round, as returned by `GET /tournaments/{id}/rounds/`. */
export interface TournamentRound {
  id: string;
  tournament_id?: string;
  round_id: string;
  round_number: number;
  name?: string;
  holes_per_round?: number;
  status?: string;
  scheduled_date?: string | null;
  is_complete?: boolean;
  /** What `GET /tournaments/{id}/rounds/` actually sends (joined from the
   *  linked round): its name, date and tee time. */
  round_name?: string | null;
  round_date?: string | null;
  start_time?: string | null;
  is_final_round?: boolean;
}

/**
 * A single approved scoring scope for a marshal/official. `tournament` grants
 * the whole field; `team` and `player` narrow entry to specific targets.
 */
export interface TournamentScoringScope {
  id?: string;
  tournament_id?: string;
  account_id?: string;
  scope_type: "tournament" | "team" | "player";
  team_id?: string | null;
  team_name?: string | null;
  player_account_id?: string | null;
  player_first_name?: string | null;
  player_last_name?: string | null;
  /**
   * Holes this scope is limited to. `null`/omitted means every hole; a
   * non-empty array restricts entry to exactly those hole numbers.
   */
  hole_numbers?: number[] | null;
  is_active?: boolean;
  approved_at?: string | null;
}

/** A golfer the signed-in marshal is permitted to score for. */
export interface TournamentScoreTarget {
  account_id: string;
  first_name?: string | null;
  last_name?: string | null;
  username?: string | null;
  team_id?: string | null;
  team_name?: string | null;
  player_account_id?: string | null;
}

/** Response of `GET /tournaments/{id}/scoring-dashboard/`. */
export interface TournamentScoringDashboard {
  tournament_id: string;
  account_id: string;
  registration_role?: string | null;
  permissions: TournamentScoringScope[];
  targets: {
    players: TournamentScoreTarget[];
    teams: TournamentScoreTarget[];
    tournament_scope: boolean;
    /**
     * Holes this marshal may enter scores for. `null`/empty means every hole;
     * a non-empty array restricts the hole selector to exactly those holes.
     */
    allowed_holes?: number[] | null;
  };
}

/** One entry of the incremental tournament score-event feed. */
export interface TournamentScoreEvent {
  id?: string;
  tournament_id?: string;
  round_id?: string | null;
  sequence?: number;
  event_type?: string;
  account_id?: string | null;
  hole_number?: number | null;
  strokes?: number | null;
  created_at?: string | null;
}

/** Response of `GET /tournaments/{id}/score-events/`. */
export interface TournamentScoreEventsPage {
  tournament_id: string;
  since_seq: number;
  next_seq: number;
  events: TournamentScoreEvent[];
}

/**
 * One of my own tournament registrations, as returned by
 * `GET /tournaments/my-registrations/`. `scopes` is populated for confirmed
 * marshal/official roles and lists the approved scoring assignments.
 */
/** One marshal/official on a tournament and the holes they cover. */
export interface MarshalRosterEntry {
  account_id: string;
  name: string;
  role?: string | null;
  /** Assigned hole numbers, ascending. Empty with `all_holes` = every hole. */
  holes: number[];
  all_holes: boolean;
}

/** A round of a tournament the account is registered in, as returned inside
 *  `MyTournamentRegistration`. Mirrors the backend's json_build_object. */
export interface MyTournamentRegistrationRound {
  id: string;
  round_id: string;
  round_number: number;
  round_name?: string | null;
  round_date?: string | null;
  start_time?: string | null;
  is_final_round?: boolean;
  is_complete?: boolean;
}

export interface MyTournamentRegistration {
  tournament_id: string;
  tournament_name?: string;
  tournament_status?: string;
  start_date?: string | null;
  end_date?: string | null;
  registration_role: string;
  roles: string[];
  registration_status: string;
  /** Venue as entered by the admin ("Ikeja Golf Club"), when set. */
  venue_name?: string | null;
  /** Course the tournament is played on, when set. Falls back to `venue_name`. */
  course_name?: string | null;
  course_id?: string | null;
  holes_per_round?: number | null;
  number_of_rounds?: number | null;
  /** Every round of this tournament with its date and tee time. */
  tournament_rounds: MyTournamentRegistrationRound[];
  /** Display names of approved marshals/officials on this tournament. */
  marshal_names: string[];
  /** Every marshal/official on the tournament with the holes they cover (marshal viewers only). */
  marshal_roster?: MarshalRosterEntry[];
  scopes: TournamentScoringScope[];
}

/** Who a tournament lets in. `all` is open entry. */
export type TournamentParticipationType =
  | "all"
  | "members_only"
  | "non_members_only";

/**
 * A tournament with registration open that the current account is allowed to
 * enter. Returned by `GET /tournaments/joinable/`, which resolves membership
 * server-side so the client never has to know the rules.
 */
export interface JoinableTournament {
  id: string;
  name: string;
  description?: string | null;
  venue_name?: string | null;
  course_name?: string | null;
  status?: string;
  start_date?: string | null;
  end_date?: string | null;
  registration_start_date?: string | null;
  registration_end_date?: string | null;
  entry_fee?: string | number | null;
  entry_fee_member?: string | number | null;
  entry_fee_non_member?: string | number | null;
  /** The fee this account pays (member vs non-member on the start date). */
  your_entry_fee?: number;
  your_fee_tier?: "member" | "non_member";
  is_member_pricing?: boolean;
  currency?: string | null;
  max_participants?: number | null;
  min_participants?: number | null;
  /** Whether the account already has a pending or confirmed registration. */
  already_registered: boolean;
  /** Human-readable form of `participation_type`, ready to display. */
  participation_label: string;
  participation_type: TournamentParticipationType;
  registration_requires_approval?: boolean | null;
  number_of_rounds?: number | null;
  registered_count: number;
  /** Remaining places, or null when the tournament is uncapped. */
  spots_left: number | null;
}

/**
 * The nested player object the scoreboard returns inside each entry. Note this
 * is an object, NOT a pre-formatted name string — callers must resolve a
 * display name themselves via `display_name` with a first/last fallback.
 */
export interface ScoreboardEntryPlayer {
  first_name?: string | null;
  last_name?: string | null;
  display_name?: string | null;
  username?: string | null;
  tybid?: string | null;
  profile_image_url?: string | null;
  handicap?: number | null;
  /** Playing handicap frozen at registration (index x allowance). */
  playing_handicap?: number | null;
}

/**
 * Cut information for the standings table. This is an OBJECT describing where
 * the cut falls — the number of players still in is `qualified_count`, not a
 * bare row index.
 */
export interface ScoreboardCutline {
  enabled: boolean;
  active: boolean;
  after_round: number | null;
  top_n: number | null;
  evaluated_round: number | null;
  cut_to_par: number | null;
  cut_to_par_label: string | null;
  cut_total_strokes: number | null;
  ties_at_cut: number;
  qualified_count: number;
}

/** One round row in the scoreboard's round strip. */
export interface ScoreboardRound {
  round_id: string;
  round_number: number;
  name?: string | null;
  hole_count: number;
  is_complete: boolean;
}

/**
 * A single row of the tournament standings.
 *
 * Every numeric field is nullable: a player who has not yet posted a card (or
 * is yet to tee off) legitimately has `null` totals, so callers must render a
 * placeholder rather than assuming a number. Prefer the pre-formatted
 * `*_label` fields where present, falling back to the raw number.
 */
export interface ScoreboardEntry {
  account_id: string;
  player: ScoreboardEntryPlayer;
  position: number | null;
  /** "1", "T3" (shared), "WD", "DNF" or "-" -- render this, not `position`. */
  position_label: string;
  /** True when this position was decided on countback (back 9/6/3/1). */
  countback_applied?: boolean;
  /** Finished their latest round (only finished players are split on countback). */
  finished?: boolean;
  entry_status?: "active" | "withdrawn" | "dnf";
  has_score: boolean;
  scoring_mode?: string;
  /** e.g. "12" — already a display string from the backend. */
  thru: string | number;
  today: number | null;
  today_label: string | null;
  total_strokes: number | null;
  total_gross_strokes: number | null;
  total_net_strokes: number | null;
  par_played: number | null;
  to_par: number | null;
  to_par_label: string | null;
  holes_played: number;
  round_splits: Record<string, unknown>;
  cut_status?: string | null;
  /** The round `today`/`thru` describe (the player's latest-scored round). */
  today_round_id?: string | null;
  /** Hole-by-hole card for that round, in hole order. */
  today_holes?: ScoreboardHole[];
}

export interface ScoreboardHole {
  hole_number: number;
  strokes: number;
  par: number;
  net?: number;
  /** Relative to par, net or gross per the event's scoring mode. */
  to_par?: number;
}

export interface Scoreboard {
  tournament: Tournament;
  rounds: ScoreboardRound[];
  cutline?: ScoreboardCutline | null;
  entries: ScoreboardEntry[];
}

/* Payments */
export interface PaymentConfirmation {
  /** "success" | "pending" | "failed" | "refunded" (late payment for an
   *  expired booking whose seats were gone -> refunded to the wallet) |
   *  "refund_pending" (the wallet refund couldn't be made; staff will refund). */
  status: string;
  payment?: unknown;
  booking?: unknown;
  message?: string;
  refund_method?: "wallet";
  refund_amount?: number | null;
}

/* Wallet — non-withdrawable, non-transferable store credit (see
 * apps/api/src/services/payment.py's wallet methods for the full contract). */
export interface Wallet {
  balance: number;
  currency: string;
}

export interface WalletTransaction {
  id: string;
  account_id: string;
  type: "topup" | "debit" | "refund";
  amount: number;
  balance_after: number;
  payment_id?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface WalletTopupResult {
  payment_id: string;
  payment_reference: string;
  authorization_url: string | null;
  access_code: string | null;
  amount: number;
  currency: string;
  status: string;
}

/* Settings */
/** `GET /tee_times/settings/booking/` — a small, always-available subset of
 * booking rules (unlike `SystemSettings`/`GET /settings`, this one returns a
 * flat object matching this shape directly, not a keyed settings array). */
export interface BookingSettings {
  booking_window_days: number;
  /** Free-cancellation window (hours before tee time); default 24. */
  booking_cancellation_hours: number;
  max_players_per_tee_time: number;
  max_bookings_per_account_per_day: number;
  tee_time_interval_minutes: number;
  check_in_opens_minutes_before?: number;
  check_in_closes_minutes_after?: number;
  cancellation_policy_text?: string;
  /** Weekday ("saturday") -> "HH:MM" after which golfers can't book that day's tee times. */
  booking_closes_at?: Record<string, string>;
}

export interface SystemSettings {
  app_name: string;
  app_version: string;
  minimum_app_version: string;
  support_email: string;
  maintenance_mode: boolean;
  registration_enabled: boolean;
  analytics_enabled: boolean;
  booking_window_days: number;
  max_players_per_tee_time: number;
  tee_time_interval_minutes: number;
  booking_cancellation_hours: number;
  payment_currency: string;
  refund_policy_days: number;
  payment_timeout_minutes: number;
  min_handicap: number;
  max_handicap: number;
  handicap_calculation_rounds: number;
}

/* Notifications */
export interface AppNotification {
  id: string;
  user_id: string;
  type: string;
  title: string;
  message: string;
  data: Record<string, unknown> | string | null;
  is_read: boolean;
  is_action_required: boolean;
  action_url: string | null;
  created_at: string;
  updated_at: string;
  read_at?: string | null;
  /** Server-assigned grouping — see NotificationCategoryKey. Older rows may
   *  not carry it; the app derives one from `type` as a fallback. */
  category?: NotificationCategoryKey | string | null;
  image_url?: string | null;
}

export type NotificationCategoryKey =
  | "bookings"
  | "rounds"
  | "tournaments"
  | "club_news"
  | "achievements"
  | "account";

/** One row of `GET /notifications/preferences/` — where a category is
 *  delivered (push to the phone, and/or the in-app inbox). */
export interface NotificationCategoryPref {
  key: NotificationCategoryKey | string;
  label: string;
  description?: string | null;
  push: boolean;
  in_app: boolean;
  /** Always-on categories (e.g. account notices) can't be switched off. */
  locked?: boolean;
}

/** `PUT /notifications/preferences/` takes a partial update. */
export interface NotificationPreferencesUpdate {
  categories?: { key: string; push?: boolean; in_app?: boolean }[];
  booking_nudge?: { enabled?: boolean; time?: string };
}

export interface NotificationPreferences {
  categories: NotificationCategoryPref[];
  /** The daily "book a round" nudge, sent only when the golfer has nothing
   *  booked. `time` is local club time, "HH:MM". */
  booking_nudge: { enabled: boolean; time: string };
}

/** A "remind me to book" request: a push at `remind_at` linking to the tee
 *  sheet for `target_date`. */
export interface BookingReminder {
  id: string;
  remind_at: string;
  target_date?: string | null;
  note?: string | null;
  status: string;
  created_at?: string;
}

export interface CreateBookingReminderPayload {
  remind_at: string;
  target_date?: string | null;
  note?: string | null;
}

/* ---------------------------- Club news ---------------------------- */

/** Rich body: a sanitized ProseMirror/TipTap JSON subset. The API strips
 *  anything outside this allow-list on write, so renderers only need to
 *  handle these node/mark types. Link hrefs are http(s) or mailto only. */
export type RichMark =
  | { type: "bold" }
  | { type: "italic" }
  | { type: "link"; attrs: { href: string } };
export type RichInline =
  | { type: "text"; text: string; marks?: RichMark[] }
  | { type: "hardBreak" };
export interface RichListItem {
  type: "listItem";
  content: RichBlock[];
}
export type RichBlock =
  | { type: "paragraph"; content?: RichInline[] }
  | { type: "heading"; attrs: { level: 2 | 3 }; content?: RichInline[] }
  | { type: "bulletList"; content: RichListItem[] }
  | { type: "orderedList"; attrs?: { start?: number }; content: RichListItem[] }
  | { type: "blockquote"; content: RichBlock[] };
export interface RichDoc {
  type: "doc";
  content: RichBlock[];
}

export type ClubNewsPostType = "announcement" | "event" | "tournament" | "offer" | "course_update";
export type ClubNewsStatus = "draft" | "pending_approval" | "scheduled" | "published";
/** `status` plus "expired" (published but past `expires_at`). */
export type ClubNewsDisplayStatus = ClubNewsStatus | "expired";
export type ClubNewsCtaType = "book_tee_time" | "open_tournament" | "external_url";

export interface ClubNewsImage {
  /** ~1600px wide variant. */
  url: string;
  /** ~600px wide variant (cards, thumbnails). */
  thumb_url?: string | null;
  width?: number | null;
  height?: number | null;
  caption?: string | null;
}

export interface ClubNewsCta {
  type: ClubNewsCtaType;
  label: string;
  /** external_url only (http/https). */
  url?: string | null;
  /** open_tournament only. */
  tournament_id?: string | null;
}

export interface ClubNewsAttendee {
  first_name: string;
  avatar_url?: string | null;
}

/** RSVP summary on event posts. `attendees` is present only when the event
 *  shows attendees (or for staff). */
export interface ClubNewsRsvpSummary {
  going_count: number;
  capacity?: number | null;
  spots_left?: number | null;
  is_going: boolean;
  is_full: boolean;
  /** RSVP is open: published, not cancelled, not started, not expired. */
  is_open: boolean;
  attendees?: ClubNewsAttendee[];
}

/** Optional fields are absent (not null) when unset: the API drops nulls. */
export interface ClubNews {
  id: string;
  title: string;
  summary?: string | null;
  /** Plain-text rendering of `body_doc` (for older clients / notifications). */
  body?: string | null;
  body_doc?: RichDoc | null;
  post_type?: ClubNewsPostType;
  image_url?: string | null;
  image_thumb_url?: string | null;
  gallery?: ClubNewsImage[];
  cta?: ClubNewsCta | null;
  /** Legacy free-text category. */
  category?: string | null;
  is_pinned?: boolean;
  is_urgent?: boolean;
  status?: ClubNewsStatus | string;
  display_status?: ClubNewsDisplayStatus;
  publish_at?: string | null;
  published_at?: string | null;
  expires_at?: string | null;
  /** tournament posts */
  tournament_id?: string | null;
  tournament_name?: string | null;
  /** offer posts */
  valid_until?: string | null;
  /** event posts */
  event_start?: string | null;
  event_end?: string | null;
  location?: string | null;
  capacity?: number | null;
  show_attendees?: boolean;
  event_cancelled_at?: string | null;
  event_cancel_reason?: string | null;
  rsvp?: ClubNewsRsvpSummary | null;
  push_sent_at?: string | null;
  approved_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface RegisterDeviceTokenPayload {
  installation_id: string;
  push_token: string;
  platform: "android" | "ios" | "web";
  token_type?: string;
  provider?: "fcm" | "apns" | "apns_voip" | "expo";
  app_version?: string;
  build_version?: string;
  device_name?: string;
  device_model?: string;
  os_name?: string;
  os_version?: string;
  manufacturer?: string;
  is_physical_device?: boolean;
}

export interface UnregisterDeviceTokenPayload {
  installation_id: string;
  token_type?: string;
  push_token?: string;
}

/** One recurring price window in a weekday's tee-time pricing settings.
 *  A tee time uses the first band with start <= time <= end. */
export interface TeeTimePriceBand {
  /** "HH:MM" */
  start: string;
  /** "HH:MM", inclusive */
  end: string;
  member_price: number;
  non_member_price: number;
  label: string;
  women_only: boolean;
}

/** POST /tee_times/bulk-pricing/ (staff/admin). */
export interface TeeTimeBulkPricingRequest {
  start_date: string;
  end_date: string;
  start_time: string;
  end_time: string;
  weekdays?: ("monday" | "tuesday" | "wednesday" | "thursday" | "friday" | "saturday" | "sunday")[];
  member_price?: number;
  non_member_price?: number;
  women_only?: boolean;
  band_label?: string | null;
  dry_run?: boolean;
}

export interface TeeTimeBulkPricingResult {
  matched: number;
  updated: number;
  with_bookings: number;
  dry_run: boolean;
}

/** Coded booking errors for women-only tee times. */
export type LadiesBookingErrorCode =
  | "gender_required"
  | "ladies_only"
  | "ladies_only_players"
  | "ladies_only_guests";

/* Support requests (/support) */
export type SupportCategory = "refund" | "booking" | "payment" | "membership" | "app" | "other";
export type SupportStatus = "open" | "in_progress" | "resolved" | "closed";
export type SupportAuthorRole = "golfer" | "staff";

export interface SupportMessage {
  id: string;
  author_role: SupportAuthorRole;
  author_name: string;
  body: string;
  created_at: string;
}

export interface SupportBookingSummary {
  id: string;
  booking_reference: string | null;
  tee_date: string | null;
  tee_time: string | null;
  total_price: number | null;
  booking_status: string | null;
}

export interface SupportPaymentSummary {
  id: string;
  reference: string | null;
  amount: number | null;
  status: string | null;
}

/** Staff views only (`/support/admin/...`). */
export interface SupportGolferSummary {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  tybid: string | null;
}

export interface SupportRequest {
  id: string;
  /** e.g. "SR-7K3Q9P" */
  reference: string;
  category: SupportCategory;
  subject: string;
  message: string;
  status: SupportStatus;
  booking_id: string | null;
  payment_id: string | null;
  booking?: SupportBookingSummary | null;
  payment?: SupportPaymentSummary | null;
  golfer?: SupportGolferSummary;
  assigned_to: string | null;
  created_at: string;
  updated_at: string;
  last_message_at: string;
  resolved_at: string | null;
  /** Present on single-request responses, not on list items. */
  messages?: SupportMessage[];
}

/** POST /support/requests/ */
export interface CreateSupportRequest {
  category: SupportCategory;
  subject?: string;
  message: string;
  booking_id?: string;
  payment_id?: string;
}

/** POST /support/requests/{id}/messages/ and /support/admin/requests/{id}/messages/ */
export interface SupportReplyRequest {
  body: string;
  /** Staff only; defaults to moving open -> in_progress. */
  status?: SupportStatus;
}

/** PATCH /support/admin/requests/{id}/ */
export interface SupportRequestUpdate {
  status?: SupportStatus;
  assigned_to?: string | null;
}

/** Top-level `counts` on GET /support/admin/requests/ (next to `data` and `meta`). */
export type SupportStatusCounts = Record<SupportStatus, number>;

export type SupportErrorCode =
  | "support_too_many_open"
  | "support_rate_limited"
  | "support_not_found"
  | "support_category_invalid"
  | "support_status_invalid"
  | "support_message_required"
  | "support_message_too_long"
  | "support_subject_too_long"
  | "support_booking_not_found"
  | "support_payment_not_found"
  | "support_assignee_invalid"
  | "support_nothing_to_update";

export type SupportNotificationType =
  | "support_request_created"
  | "support_message_golfer"
  | "support_reply"
  | "support_resolved";

/** System settings `support` section (Admin -> System Settings). */
export interface SupportSettings {
  email: string;
  phone: string;
  whatsapp: string;
}

/** Club contact fields on GET /config/public/ ("" when unset; hide empty ones). */
export interface PublicSupportConfig {
  support_email: string;
  support_phone: string;
  support_whatsapp: string;
}
