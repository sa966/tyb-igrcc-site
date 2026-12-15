# TYB Golf — Page Review Checklist

Read-only review of every route in the mobile app (`apps/mobile/src/app/**`, all
workspaces) and the admin console (`apps/management/src/app/**`), done
2026-10-10 against the working tree. Line numbers are from that snapshot; other
work in flight may shift them slightly.

**Out of scope here (being reworked in parallel; only issues outside that work
are listed):** notifications inbox/detail/settings + club news, profile edit and
handicap requests, achievements, scoreboard/leaderboard, the custom dialog
migration, press-feedback/typography polish, booking-gated rounds, closed days,
and the force-update screen.

**Legend**

- **P1**: broken, misleading or risky for users (wrong data, lost work, store-policy gap).
- **P2**: noticeable UX or quality gap.
- **P3**: polish.

---

## Mobile app

### Auth

#### `/` (`app/index.tsx`) and `/payment` (`app/payment.tsx`)
- [ ] [P3] `index.tsx:7` returns `null` while auth loads; the splash has already hidden by then (fonts-loaded), so a cold start can flash a blank screen. Keep the splash up until `status !== "loading"`.
- [ ] [P2] `payment.tsx:14` deep-link allow-list omits `/player/booking-detail` and `/player/payment-status`. A Paystack return with `deeplink=/player/payment-status` falls back to home, and the user never sees confirmation.

#### `/welcome` (`app/welcome.tsx`)
- [ ] [P2] Error text (`:153`) is `tone="danger"` red on a near-black video overlay, so contrast is poor and it's easy to miss. Use the inverted `FormAlert` like login/register.
- [ ] [P2] "Continue with Email" and "Already have an account? Log In" (`:174-196`) both go to `/login`. Drop one, or make "Continue with Email" go to `/register`.
- [ ] [P2] The background video autoplays and loops (`:75-79`) regardless of Reduce Motion or Low Power. Pause it and show the first frame when Reduce Motion is on.
- [ ] [P3] Hardcoded colours (`#fff`, `#000`, `#1a1a1a`, `rgba(...)`, `#1B5E3A` at `:128,159,168,208,215`). Move them to tokens (`semantic.colors.textInverse`, an `overlay` scrim token).
- [ ] [P3] `BrandedButton` has no `accessibilityLabel` or `accessibilityState={{ busy }}` while loading.

#### `/login` (`app/login.tsx`)
- [ ] [P2] The "Forgot password?", "Create an account" and "Continue as guest" text links (`:95,111,133`) have no `accessibilityRole="link"`/label and render small, roughly 16pt-tall targets. Use `hitSlop` ≥ 12 or full-height rows.
- [ ] [P2] The password field has no `onSubmitEditing={submit}` / `returnKeyType="go"`, so "Go" on the keyboard does nothing.
- [ ] [P3] Subtitle says "Sign in to TYB" (`:72`). Rename to "TYB Golf" across auth copy.
- [ ] [P3] "Continue as guest" is `rgba(255,255,255,0.4)` (`:134`), which fails contrast.

#### `/register` (`app/register.tsx`)
- [x] [P1] The "I agree to the club rules…" row (`:216-232`) is a **pre-ticked, non-interactive** checkmark, so the user never actively consents, and the rules/policy aren't linked. Make it a real toggle that's required before "Create account", with links to the terms and privacy pages. (fixed)
- [ ] [P2] Username uniqueness and email format aren't validated until submit (`:109-135`); step 1 only checks for empty values. Add inline email-format validation and a password-strength hint.
- [ ] [P3] Placeholder email `adeola.bankole@tybgolf.com` (`:162`) implies a club domain account is needed. Use `you@example.com`.

#### `/forgot-password` and `/reset-password`
- [ ] [P2] The field is labelled "Email or membership number" (`forgot-password.tsx:45`) but uses `keyboardType="email-address"`, and the copy says "reset link" while a 6-digit **code** is sent. Align the label, keyboard and button copy ("Send code").
- [ ] [P3] `reset-password.tsx:68` OTP field lacks `textContentType="oneTimeCode"` / `autoComplete="sms-otp"`.
- [ ] [P3] `reset-password.tsx:82` "Back to sign in" uses `router.back()`, which returns to forgot-password, not sign in.

#### Shared auth layout (`components/auth-layout.tsx`)
- [x] [P1] No `ScrollView` / `KeyboardAvoidingView` (`:26-40`). On smaller phones register step 1 (5 fields plus social buttons) and reset-password (4 fields) push the submit button under the keyboard or off-screen with no way to scroll. (fixed)

### Player

#### `/player` home (`app/player/index.tsx`)
- [x] [P1] "Upcoming tee times" (`:177-180`) filters only on paid status and **not on date**, then sorts ascending and takes the first 3. A player with history sees their *oldest past* bookings as "upcoming". Reuse `upcomingBookings` (`:134`). (fixed)
- [x] [P1] `respondToInvite` (`:101-116`) swallows errors: tapping Accept/Decline on a failing request just stops the spinner with no message. (fixed)
- [ ] [P2] A 1-second `setInterval` (`:118-122`) re-renders the whole 730-line screen every second for the countdown. Move the countdown into its own small component.
- [ ] [P2] The bell (`:199-208`), avatar/workspace switcher (`:209`) and wallet "+" (`:258-264`, **20×20 pt**) have no `accessibilityLabel`; the unread dot isn't announced; and the "+" target is far below 44 pt.
- [ ] [P2] The wallet top-up uses a raw `Modal animationType="slide"` (`:685`), so the scrim slides up with the sheet. Use the kit `Sheet` or `Dialog`.
- [ ] [P2] Wallet balance, unread count and invites load once on mount (`:92-99`) and never refresh on focus, unlike `useHomeData`. Returning from a booking or top-up shows stale values.
- [ ] [P3] Tapping a peeked booking previews it, then snaps back after 4 s (`:150-155`). That's surprising; keep the selection until the user changes it.
- [ ] [P3] Hardcoded gradient `#2E8B57/#1B5E3A/#0D3B20` (`:289`) and `#0D3B20` (`:389`) duplicate `CENTER_TAB` colours. Add a `gradients.brand` token.
- [ ] [P3] No pull-to-refresh on the home scroll (only 3 screens in the app have `RefreshControl`).

#### `/player/book` (`app/player/book.tsx`)
- [ ] [P2] Full slots (`booked >= capacity`) stay selectable (`:232` disables only on `!is_available`), and the player count isn't checked against the remaining seats. The booking then fails at payment. Disable full slots and cap the players picker at `capacity - booked`.
- [ ] [P2] The players picker is hardcoded `[1,2,3,4]` (`:197`) with **28×28 pt** targets (`:202`). Read `max_players_per_tee_time` and use 44 pt targets.
- [ ] [P2] A fetch error (`:75`) shows "No morning tee times — try another time", which can't be told apart from a genuinely empty day. Show an error with Retry.
- [ ] [P3] Only 7 days are shown, while the booking window setting is 30 days. Make the strip scroll further or add a date picker.
- [ ] [P3] Unused `SlidersHorizontal` import (`:4`).

#### `/player/book-summary` (`app/player/book-summary.tsx`)
- [x] [P1] The "Caddie & cart: **Included**" line (`:204-205`) is hardcoded, which promises something the club may not provide. Remove it or drive it from settings. (fixed)
- [ ] [P2] The total shown (`:82`) assumes the booker's per-player price for every seat; the backend prices members and guests separately. Show "estimated" or fetch a server quote.
- [ ] [P2] "You" row subtitle `profile?.membership_number ?? "Member"` (`:162`) labels non-members as "Member". Use `membershipLabel(profile)`.
- [ ] [P2] The payment-method rows (`:216-247`) lack `accessibilityState={{ selected }}`, so screen readers can't tell which method is chosen.
- [ ] [P3] `slot.date` is shown raw as ISO (`:148`). Format it like other screens ("Sat 12 Oct").

#### `/player/payment-status` (`app/player/payment-status.tsx`)
- [x] [P1] `isWallet = provider === "wallet" || status === "success"` (`:33`) means **any immediately successful Paystack payment is announced as "Paid from your TYB Wallet"** (`:225`). (fixed)
- [x] [P1] The failure copy is hardcoded: "Your bank declined the transfer" (`:223`) and "Nothing was debited. Your tee time is held for 12 more minutes" (`:160`). This shows for abandoned or expired payments too, and the 12-minute claim isn't tied to `payment_expires_at`. (fixed)
- [ ] [P2] Two polling paths run at once (`verifyPayment` at `:62-73` and the 4 s `paymentStatus` interval at `:75-112`). After 90 attempts it stops silently, still "Verifying". Use one poller and add a timeout state with guidance.
- [ ] [P2] The step list marks "Booking confirmed" as *current*, not done, when confirmed (`activeIndex` 2 at `:142`).
- [ ] [P3] The spinner loop (`:128-136`) ignores Reduce Motion.

#### `/player/bookings` (`app/player/bookings.tsx`)
- [x] [P1] The date tile shows `booking_date` (when it was *purchased*, `:61-62`), not the tee date, and the row never shows the tee time. Users read the purchase date as their tee date. (fixed)
- [ ] [P2] A load error shows "No bookings yet / Book your first round" (`:20,41-50`), which is misleading.
- [ ] [P2] The list is silently capped at 12 (`:52`) with no "load more"; it's sorted by purchase date.
- [ ] [P3] Raw status `success` is shown as the chip label (`:71`); "1 players" plural (`:69`).

#### `/player/booking-detail` (`app/player/booking-detail.tsx`)
- [ ] [P2] It fetches *all* bookings and filters client-side to find one (`:26-27`) instead of `GET /tee_times/bookings/{id}/`. That's slow, and old bookings outside the page show "Booking not found".
- [ ] [P2] There's no cancel-booking action, though `cancelBooking` exists in the client. There's also no add-to-calendar or directions.
- [ ] [P3] The date tile uses `booking_date` (`:90-91`) while the subtitle uses `tee_date` (`:99`), so they can disagree.
- [ ] [P3] The back button (`:61`) has no `accessibilityLabel`.

#### `/player/play-setup` (`app/player/play-setup.tsx`)
- [x] [P1] The **Grouping (Pairs/Team)** and **Scoring (Stableford/Match play)** choices (`:27-35`, `:119-125`) only change the round *name*. Nothing is sent to the backend, so every round is scored as individual stroke play while the UI promises otherwise. Wire them to `game_format`, or remove/disable them as "Coming soon". (fixed: Stableford built; pairs/team/match hidden)
- [ ] [P2] The tee box cycles through hardcoded `["White","Yellow","Blue","Red"]` (`:57`) instead of the course's real tee boxes, and the default playing handicap `index × 0.95` ignores course/slope rating.
- [ ] [P3] `getAccount` errors per seeded member are swallowed (`:189`), so a missing member silently drops out of a booking-locked party.

#### `/player/live-scoring` (`app/player/live-scoring.tsx`)
- [x] [P1] The "End round" menu action (`:512`, `endRound` `:445-450`) clears the round locally **without completing it on the server and without confirming**. The round stays "In progress" forever and the player loses their place. Either complete it (with a confirmation) or rename it "Leave round" and keep it resumable. (fixed)
- [x] [P1] On the last hole, `completeRound()` is fire-and-forget (`:428-430`). If offline, the round is never completed and nothing is queued for retry (unlike hole scores). (fixed)
- [ ] [P2] "Complete round" accepts unscored holes silently (`:418-423`). Show a review step listing gaps before finishing.
- [ ] [P2] The round options menu is built from a 4-button alert dialog (`:501-517`). Use an action sheet.
- [ ] [P3] The scorecard rows' fixed `ROW_H` won't grow with Dynamic Type, so large text clips.

#### `/player/round-settings` (`app/player/round-settings.tsx`)
- [ ] [P2] Changing hole type mid-round (`:152-153`, `:168-185`) resets to hole 1 and can orphan scores already entered outside the new hole set. There's no warning.
- [ ] [P2] The hand-rolled "Net scoring" toggle (`:375-387`) is `accessibilityRole="button"` with no checked state and snaps without animation. Use the kit switch (being built) with `role="switch"`.

#### `/player/rounds` and `/player/round-detail`
- [ ] [P2] `rounds.tsx:22-26` load errors show "No rounds yet". Show an error with Retry.
- [ ] [P3] `rounds.tsx:107` shows raw `r.type` ("regular") and is capped at 100 rounds with no paging.
- [ ] [P2] `round-detail.tsx:59` sorts by `net` even for gross-scored rounds, and the hole strip (`:73-81`) has no par row or colour coding. It's hard to read compared with the live scorecard.
- [ ] [P3] `round-detail.tsx:53` shows the raw `hole_type` ("full_18") and ISO date.

#### `/player/stats` (`app/player/stats.tsx`)
- [x] [P1] "Playing HCP" is `Math.round(index)` (`:62-64`), not a course/playing handicap. The grade badge is derived from *rounds played* (`:69`, `played > 60 → "B"`) instead of `gradeFor(index)`, so the screen shows wrong handicap facts. (fixed)
- [ ] [P2] No loading state: zeros and "No rounds recorded yet" render until data arrives (`:15-20`).
- [ ] [P3] `activeTab="profile"` (`:45`), though it's reached from Home quick actions.

#### `/player/membership` and `/player/membership-history`
- [ ] [P2] "Pay {fee}" for unpaid dues (`membership.tsx:107-112`) routes to *Booking payments*, which can't take dues. It's a dead end.
- [ ] [P2] The error state (`membership.tsx:70-73`) has no Retry button; `membership-history.tsx:44` turns errors into "No dues records".
- [ ] [P3] `membership-history.tsx:38` stamps the *current* membership number onto every historical record.
- [ ] [P3] Status chips show raw lowercase statuses ("new", "paid").

#### `/player/transactions` (`app/player/transactions.tsx`)
- [ ] [P2] Pending and cancelled bookings are listed as debits (`:41-49`), and wallet *debits* are filtered out (`:51`). The activity doesn't reconcile with the balance shown above it.
- [ ] [P2] The list is capped at 8 rows (`:167`) with no "see more"; errors become an empty state.
- [ ] [P3] Top-up error colour `#FFD9A0` is hardcoded (`:122`). This top-up UI is duplicated in home and profile (three copies).

#### `/player/invite-guest` (`app/player/invite-guest.tsx`)
- [ ] [P2] Error copy concatenates "We couldn't send that invite. ({raw error})" (`:28`), which exposes server internals. Use `serverErrorMessage` with friendly fallbacks, e.g. for the new "seats left" message.
- [ ] [P3] The keyboard "Send" return key isn't wired (`onSubmitEditing`).

#### `/player/tournaments` and `/player/tournament-detail`
- [x] [P1] `tournaments.tsx:43-44` catch both fetches into `[]`, so `error` is never set. A network failure shows "No tournaments scheduled". (fixed)
- [ ] [P2] `e instanceof Error ? e.message` (`tournaments.tsx:67`, `tournament-detail.tsx:72,89`) shows axios's "Request failed with status code 400" instead of the server's reason. The same pattern appears **17×** across the app (see cross-cutting).
- [ ] [P2] `tournament-detail.tsx:116-123` shows "Register for this event" regardless of tournament status, unlike the list's `canRegister` (`tournaments.tsx:145`).
- [ ] [P2] The entry fee says "Pay at the club office" (`tournament-detail.tsx:263`), with no in-app payment even though Paystack and the wallet exist.
- [ ] [P3] Raw ISO dates (`tournaments.tsx:176`, `tournament-detail.tsx:28-34`). The footer "Back" button duplicates the tab bar and the header back.

#### `/player/workspace-switcher` (`app/player/workspace-switcher.tsx`)
- [ ] [P3] `switchWorkspace` has no busy state or error handling (`:45-48`). Locked roles are still listed for golfers who'll never have them; hide them.

#### `/player/settings` (`app/player/settings.tsx`) and `/player/profile` (non-notification, non-edit parts)
- [x] [P1] (fixed: Profile → "Notifications & settings") **`/player/settings` is unreachable**: no route in the app links to it (grep for `player/settings` finds nothing). Its content (notifications, security, support, sign-out) is duplicated in `profile.tsx`. Pick one home for settings and link it.
- [x] [P1] There's **no in-app account deletion** and no links to Privacy Policy or Terms anywhere in the mobile app. Apple guideline 5.1.1(v) requires in-app deletion for apps with account creation; the admin site only has an info page (`/delete-account`). (fixed)
- [ ] [P2] Profile "Recent activity" (`profile.tsx` txRows) lists every booking, including pending and cancelled, as "−₦…" debits.
- [ ] [P2] The settings "Membership" row (`settings.tsx:112-117`) shows `membership_number ?? "—" · plan ?? "Free" plan` and isn't tappable. Link it to `/player/membership` and use `membershipLabel`.
- [ ] [P3] Sign-out swallows errors (`settings.tsx:161`, `profile.tsx:341`). That's fine, but it should also clear cached resources (wallet, txRows) so the next user doesn't briefly see them.

### Starter

#### `/starter` tee sheet (`app/starter/index.tsx`)
- [ ] [P2] Fetch errors are swallowed by `useStarterSheet` and shown as "No bookings for this date yet". On a desk device that's a real operational risk.
- [ ] [P2] The previous/next day chevrons (`:77-91`) have no `accessibilityLabel`, and the date shows as raw ISO (`:73`). There's also no "Today" jump after paging away.
- [ ] [P3] Rows show `players_count` with no noun (`:147`). "Action needed" (`:158`) doesn't say what action.
- [ ] [P3] The sheet doesn't auto-refresh. Starters need a manual refresh, which only exists in the empty state (`:108-113`). Add pull-to-refresh and a focus refresh.

#### `/starter/check-in` (`app/starter/check-in.tsx`)
- [ ] [P2] Errors use `e.message` (`:97,115`), so the server's eligibility reasons ("their tee-time booking hasn't been confirmed") are lost.
- [ ] [P2] The header back and scan icon buttons (`:152,156`) have no labels.
- [ ] [P3] The search trailing button only works after the keyboard is dismissed (`Screen`'s ScrollView lacks `keyboardShouldPersistTaps="handled"`).

#### `/starter/walk-ins` (`app/starter/walk-ins.tsx`)
- [ ] [P2] Errors use `e.message` (`:177`). The players picker is **30×30 pt** (`:261`). The hand-rolled auto-check-in toggle (`:394-402`) has no `role="switch"`.
- [ ] [P3] The default amount when no manual amount is entered isn't shown before submit (`:104-116`), so the starter can't confirm what will be charged.

#### `/starter/scan` (`app/starter/scan.tsx`)
- [ ] [P2] When permission is permanently denied (`:86-92`), there's no "Open Settings" button (`Linking.openSettings()`).
- [ ] [P3] No torch toggle for evening play; no haptic or visual confirmation on a successful scan before navigating.
- [ ] [P3] The back button (`:66-72`) has no label and goes to check-in rather than back.

#### `/starter/more` (`app/starter/more.tsx`)
- [ ] [P2] Sign out (`:21`) has **no confirmation**, unlike the player app, and it's the footer's primary action, so it's easy to hit on a shared desk device.
- [ ] [P3] The "Starter desk" card is decorative and looks tappable. Shows raw `account_type` ("staff"). There's no workspace switch here (it only exists on the tee sheet).

### Marshal

#### `/marshal` find round (`app/marshal/index.tsx`)
- [ ] [P2] Errors use `e.message` (`:37`). A code that matches nothing and a network failure both read as "No round matches that code" once `results` is reset.
- [ ] [P3] Shows `r.id.slice(-6)` as the code when no code exists (`:115`). That isn't searchable, so it's confusing.

#### `/marshal/rounds` (`app/marshal/rounds.tsx`)
- [ ] [P3] No auto-refresh or pull-to-refresh for "active" rounds; the Retry only appears on error.

#### `/marshal/scoring` (`app/marshal/scoring.tsx`)
- [x] [P1] Unsaved card edits are **lost** on back or tab switch (`:217` `router.replace`). There's no dirty-state guard, and scores are only saved by an explicit "Save scores". (fixed)
- [x] [P1] "Complete round" (`:234-236`, `completeRound` `:161-174`) has no confirmation and **doesn't save pending edits first**, so unsaved strokes are dropped and the round is locked. (fixed)
- [ ] [P2] Errors use `e.message` (`:156,170`). There's no offline queue: a failed save loses the whole card's edits unless retried manually.

#### `/marshal/tournaments`, `/marshal/tournament-rounds`, `/marshal/tournament-scoring`
- [x] [P1] `tournament-scoring.tsx` has the same unsaved-edits loss on back (`:355` `router.replace`) as marshal scoring, for official tournament scores. (fixed)
- [ ] [P2] Errors use `e.message` (`tournament-scoring.tsx:146,290`, `tournaments.tsx:53`, `tournament-rounds.tsx:38`).
- [ ] [P3] The tournament-scoring footer hint calls entered-but-unsaved cells "scores entered" (`:315-317`). Say "unsaved" so marshals know to save.

---

## Admin console

### Shell and auth
- [ ] [P2] The product name is inconsistent: metadata says "TYB IGRCC" (`layout.tsx:17`, terms, privacy, delete-account) while the app is now "TYB Golf". Pick one brand string and centralise it.
- [ ] [P3] `LoginClient.tsx` and `StarterLoginClient.tsx` log to `console` in production (2 each).
- [ ] [P3] `app/marshal/_page.tsx` is a dead file (`export {}`). Delete it.

### `/dashboard` (`(management)/dashboard/DashboardClient.tsx`)
- [ ] [P2] The comment at `:57-59` admits `placeholderData` renders before real data, so stat cards briefly show **0 accounts / ₦0 revenue** as if real. Show skeletons until the first fetch settles.
- [ ] [P2] Stat cards aren't clickable, and the dashboard lacks operational items: today's tee sheet, rounds in progress, pending membership approvals (the subtitle counts them, `:41-43`, but doesn't link to them), handicap requests and failed payments.
- [ ] [P3] `app-statistics/AppStatisticsClient.tsx:62` hardcodes `bg-[#f4f9f2]`.

### `/accounts` and `/accounts/[accountId]`
- [ ] [P2] "Deactivate account" (`AccountDetailClient.tsx:524-533`, `handleToggleActive` `:163-170`) fires immediately with **no confirmation**, which locks a golfer out.
- [ ] [P3] The edit form sends `firstName || undefined` etc. (`AccountClient.tsx:269-276`), so an admin can't clear a field (phone, username).
- [ ] [P3] Hardcoded `border-red-200 text-red-700` (`AccountDetailClient.tsx:538`) instead of the `destructive` token.

### `/tee-times` (`(management)/tee-times/TeeTimesClient.tsx`)
- [ ] [P2] Tee times on **closed weekdays** are hidden from golfers but shown here as normal "Available" rows. Add a "Closed day" badge and a bulk-cancel action so staff can tidy them.
- [ ] [P2] There's no date-range filter. The list mixes past and future slots across months (only search and availability filters, `:155`).

### `/scorecards` (`(management)/scorecards/ScorecardsClient.tsx`)
- [ ] [P1] **Delete scorecard, tee box and hole are one-click with no confirmation** (`handleDeleteScorecard` `:474`, `handleDeleteTeeBox` `:394`, `handleDeleteHole` `:464`; buttons `:563,631,710,1103`). These delete course data referenced by every round's net and par calculations.
- [ ] [P3] At 1,382 lines the file is hard to maintain. Split it into scorecard, tee box and hole panels.

### `/rounds` (`(management)/rounds/RoundsClient.tsx`)
- [ ] [P2] "Mark complete" in the table row (`:468-480`) is one-click, styled destructive, with no confirmation. It locks the round for scoring.
- [ ] [P3] At 1,330 lines, with create, edit, participants and scores in one file.

### `/memberships` (`(management)/memberships/page.tsx`)
- [ ] [P2] A **2,467-line single page** with 10 delete mutations and 49 toasts. It's very hard to change safely. Split it into members, plans and history routes or components.
- [ ] [P3] `components/StatusBadge.tsx` hardcodes 10 hex colours. Map them to theme tokens so contrast and dark-mode work.

### `/payments` and `/payments/infrastructure`
- [ ] [P3] `PaymentInfrastructureClient.tsx` (1,160 lines) already confirms its deletes (good). "Sync" (`:631`) has no pending-state feedback beyond the button.

### `/wallet` (`(management)/wallet/WalletClient.tsx`)
- [ ] [P3] Search exists but there's effectively no pagination (1 match). With growing ledgers, add server paging.

### `/starter` and `/starter-portal` (`(management)/starter/StarterClient.tsx`)
- [ ] [P2] The 1,730-line client is shared between the admin and the public starter portal. No auto-refresh of the tee sheet, unlike marshal.

### `/marshal` (`(management)/marshal/MarshalClient.tsx`)
- [ ] [P2] Auto-refresh runs **five polling queries at 4–20 s** (`:268,339,345,351,372`) per open tab, while the backend already pushes WebSocket score events. Subscribe instead, or poll only the visible panel.
- [ ] [P3] 2,414 lines in one client.

### `/tournaments`, `/tournaments/[id]/**`
- [ ] [P3] `tournament-route-clients.tsx` hardcodes 9 hex colours. Team member removal (`:1585`) has no confirmation.

### Public pages (`/support`, `/privacy-policy`, `/terms-and-conditions`, `/delete-account`, `/repository`)
- [x] [P1] `/delete-account` is information-only (there's no request form or authenticated delete). Combined with the app having no in-app deletion, there's no self-serve deletion path at all. Add an authenticated "Delete my account" flow, or at minimum a request form, and link it from the app. (fixed)
- [ ] [P3] The legal pages use "TYB IGRCC" and have no "last updated" date near the top.

---

## Cross-cutting

- [x] [P1] **Errors indistinguishable from empty states**: `.catch(() => [])` / `setItems([])` turns failures into "No bookings / rounds / tournaments / tee times" on at least 9 screens (bookings, rounds, transactions, membership-history, tournaments, book, starter tee sheet, home invites, booking-detail). Add a shared `ErrorState` with Retry and stop mapping errors to empty data. (fixed)
- [ ] [P2] **`e instanceof Error ? e.message`** in 17 places (marshal ×10, tournaments ×4, starter ×3) shows "Request failed with status code 400". Replace them with `serverErrorMessage(e) ?? friendly fallback`.
- [ ] [P2] **Hand-built screen header** (36×36 back circle + centred title + spacer) copy-pasted on about 15 screens, most with **no `accessibilityLabel`** on the back button. Extract a `ScreenHeader` kit component with a labelled `IconButton`.
- [ ] [P2] **Touch targets below 44 pt**: wallet "+" (20 pt), book players (28 pt), walk-in players (30 pt), and text links on auth screens. Enforce a minimum in the kit (`hitSlop` default or min size).
- [ ] [P2] **Hand-rolled toggles** in round-settings and walk-ins without `role="switch"` / checked state. Replace them with the kit switch being built for settings.
- [ ] [P2] **No pull-to-refresh or focus refresh** on most lists: only `rounds`, `booking-detail` and `notifications` have `RefreshControl`, and only `rounds` and home data use `useFocusEffect`.
- [ ] [P2] **Raw API values in UI**: ISO dates, `success`/`new`/`regular`/`full_18`/`staff` strings. Add `formatDate`, `statusLabel` and `holeTypeLabel` helpers in one place.
- [ ] [P2] **No long-list virtualisation**: zero `FlatList`/`FlashList` in the app. Rounds (up to 100), bookings, transactions and walk-in slots are all `.map` inside `ScrollView`. Fine today; move histories to `FlatList` before they grow.
- [ ] [P2] **Keyboard handling**: the kit `Screen` ScrollView lacks `keyboardShouldPersistTaps="handled"`, and `AuthLayout` doesn't scroll (see auth P1).
- [ ] [P3] **Dynamic Type**: fixed row heights (`ROW_H` in scorecards, `height: 50` buttons) and 14 occurrences of 8.5–10 pt text. Audit at the largest accessibility size.
- [ ] [P3] **Hardcoded colours**: about 40 hex/rgba literals across mobile screens (welcome 11, home 10, register 7, forgot 6) and 50+ in admin (scoreboard 24, StatusBadge 10, tournaments 9). Move them to tokens.
- [ ] [P3] **Three wallet top-up UIs** (home modal, profile card, transactions card). Extract one `WalletTopup` component.
- [ ] [P3] **Admin mega-files** (memberships 2.5k, marshal 2.4k, starter 1.7k, scoreboard 1.4k, scorecards 1.4k, rounds 1.3k lines). Split them along feature panels.

## Suggested order of work

1. **Store/legal and data-trust P1s:**
   - In-app account deletion, plus privacy and terms links.
   - Consent checkbox on register.
   - The payment-status wallet/failure copy.
   - "Caddie & cart included".
   - Bookings showing purchase date instead of tee date.
   - Home "upcoming" showing past bookings.
   - Stats handicap facts.
   - The unreachable settings page.
2. **Lost-work P1s:** marshal and tournament scoring unsaved edits; marshal "Complete round"; live-scoring "End round" and offline completion; play-setup grouping/scoring options that do nothing.
3. **Error-vs-empty and error messages** (cross-cutting): a shared `ErrorState`, and `serverErrorMessage` everywhere.
4. **Admin destructive actions:** confirmations on scorecard/tee box/hole delete, account deactivate, round complete and team member removal.
5. **AuthLayout keyboard/scroll fix**, `ScreenHeader` component, touch-target and toggle accessibility.
6. **Booking-flow quality:** full-slot and seat caps, quote accuracy, booking-detail direct fetch and cancel, payment-status single poller.
7. **Remaining P2/P3 polish:** tokens, date/status formatting, refresh affordances, admin file splits, marshal polling → WebSocket.
