import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { router } from "expo-router";
import NetInfo from "@react-native-community/netinfo";
import * as LocalAuthentication from "./safe-local-authentication";
import type { AccountType, Profile, WorkspaceId } from "@tyb/schema";
import { client } from "./client";
import { secureTokenStore } from "./token-store";
import { registerForPushNotifications, unregisterDevicePush } from "./notifications";
import { isPushEnabled } from "./prefs";
import { isBiometricEnabled } from "./biometric-prefs";
import { signOutOfGoogle } from "./google-signin";
import { clearResourceCache, setResourceCacheScope } from "./resource-cache";
import { clearQueryCache, setQueryCacheOwner } from "./query-client";
import { watchSignOut } from "./watch-relay";
import { resetRoundSession, setScoreQueueOwner } from "../features/round/store";
import { resetPendingBooking } from "../features/booking/store";
import { resetCelebrations } from "../features/achievements/celebrations";
import { setMarshalRound } from "../features/marshal/store";
import { clearMarshalTournament } from "../features/marshal/tournament-store";

export type AuthStatus = "loading" | "signedIn" | "signedOut";

const WORKSPACE_KEY = "tyb.active_workspace";
/** Last successful `me()` per account, so a cold start without a
 *  connection can still restore the session (see the boot effect). */
const cachedProfileKey = (accountId: string) => `tyb.cached_profile:${accountId}`;
/** Which account's cached profile to restore on an offline cold start. */
const LAST_PROFILE_ACCOUNT_KEY = "tyb.cached_profile_account";

function cacheProfile(p: Profile) {
  AsyncStorage.multiSet([
    [cachedProfileKey(p.id), JSON.stringify(p)],
    [LAST_PROFILE_ACCOUNT_KEY, p.id],
  ]).catch(() => {});
}

async function readCachedProfile(): Promise<Profile | null> {
  try {
    const id = await AsyncStorage.getItem(LAST_PROFILE_ACCOUNT_KEY);
    if (!id) return null;
    const raw = await AsyncStorage.getItem(cachedProfileKey(id));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Profile;
    return parsed && typeof parsed === "object" && parsed.id === id ? parsed : null;
  } catch {
    return null;
  }
}

const httpStatusOf = (err: unknown): number | undefined =>
  (err as { response?: { status?: number } })?.response?.status;

/** True when a failed `me()` means the session is really over — the
 *  server refused the credentials and the refresh token was rejected (the
 *  client clears it only on a 401/403 from the refresh endpoint). A network
 *  error, timeout, 5xx, or a 401 whose refresh failed only transiently
 *  (refresh token still stored) is not an auth failure. */
async function isAuthFailure(err: unknown): Promise<boolean> {
  const status = httpStatusOf(err);
  if (status === 403) return true;
  if (status !== 401) return false;
  const refresh = await secureTokenStore.getRefreshToken().catch(() => null);
  return !refresh;
}

/** Workspaces an account role may use (first = default). */
export function allowedWorkspaces(accountType?: AccountType, isScorer?: boolean): WorkspaceId[] {
  switch (accountType) {
    case "starter":
      return isScorer ? ["starter", "player", "marshal"] : ["starter", "player"];
    case "marshal":
      return ["marshal", "player"];
    case "staff":
    case "authority":
    case "admin":
      return ["player", "starter", "marshal"];
    default:
      // A golfer/guest who is a tournament marshal gets the marshal workspace too.
      return isScorer ? ["player", "marshal"] : ["player"];
  }
}

/** The workspace an account should actually land on, honoring a remembered
 *  choice where that's reasonable. Starter and marshal accounts always land
 *  on their own workspace, ignoring any stored preference — otherwise a
 *  stale "player" value cached from before the role existed (or from
 *  earlier player-side use) silently keeps overriding the role's own
 *  landing screen every time. Multi-workspace roles (staff/authority/admin)
 *  don't have that "should always default to X" requirement, so their
 *  last-used workspace is still honored across sessions. */
function resolveInitialWorkspace(
  accountType: AccountType | undefined,
  stored: string | null,
  allowed: WorkspaceId[],
): WorkspaceId {
  if (accountType === "starter" || accountType === "marshal") return allowed[0];
  return stored && allowed.includes(stored as WorkspaceId) ? (stored as WorkspaceId) : allowed[0];
}

/** Bind account-scoped local state (resource cache, offline score queue)
 *  to the account that just signed in or was restored. */
function bindSessionState(accountId: string) {
  setResourceCacheScope(accountId);
  setQueryCacheOwner(accountId);
  void setScoreQueueOwner(accountId);
}

/**
 * Drop every piece of local state that belongs to the signed-in account —
 * run on logout and on session expiry so nothing leaks into the next
 * session on this device: cached screen data, the active round (and its
 * persisted id), the pending booking/payment,
 * queued achievement dialogs, marshal selections, and the watch session.
 * The offline score queue is only unbound in memory — its per-account copy
 * on disk is kept and replays when that account signs back in.
 */
export async function resetSessionState(): Promise<void> {
  clearResourceCache();
  void clearQueryCache();
  resetCelebrations();
  setMarshalRound(null);
  clearMarshalTournament();
  try {
    watchSignOut();
  } catch {
    // the watch bridge must never block sign-out
  }
  await Promise.all([resetRoundSession().catch(() => {}), resetPendingBooking().catch(() => {})]);
}

export interface AuthSession {
  status: AuthStatus;
  profile: Profile | null;
  /** True when the session was restored offline from the cached profile
   *  and hasn't been re-validated with the server yet. */
  profileStale: boolean;
  workspace: WorkspaceId;
  /** True when a restored (cold-launch) session must clear the biometric
   *  lock screen before its content is shown. Never set for a session that
   *  was just established interactively (password/social/guest) in this
   *  process — the user already proved identity in that flow. */
  biometricLockActive: boolean;
  unlockBiometric: () => void;
  switchWorkspace: (w: WorkspaceId) => Promise<void>;
  /** `identifier` is an email, phone number or TYBID. */
  login: (identifier: string, password: string) => Promise<Profile>;
  /** First-time activation: set the first password and sign in. */
  activateAccount: (activationToken: string, password: string) => Promise<Profile>;
  register: (input: { email: string; password: string; first_name: string; last_name: string; accepted_terms_at?: string }) => Promise<Profile>;
  loginWithGoogle: (idToken: string, opts?: { accepted_terms?: boolean }) => Promise<Profile>;
  loginWithApple: (input: {
    id_token: string;
    email?: string;
    first_name?: string;
    last_name?: string;
    accepted_terms?: boolean;
  }) => Promise<Profile>;
  guestSignIn: (invitationCode?: string) => Promise<Profile>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<Profile | null>;
}

const AuthContext = createContext<AuthSession | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [workspace, setWorkspace] = useState<WorkspaceId>("player");
  const [biometricLockActive, setBiometricLockActive] = useState(false);
  /** True while the session was restored from the cached profile because
   *  `me()` couldn't be reached on cold start; cleared once it succeeds. */
  const [profileStale, setProfileStale] = useState(false);
  const statusRef = useRef<AuthStatus>("loading");
  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  // The API client fires this once the refresh endpoint has rejected the
  // refresh token (and cleared the stored tokens): the session is over.
  useEffect(
    () =>
      client().onSessionExpired(() => {
        const wasSignedIn = statusRef.current === "signedIn";
        void resetSessionState();
        AsyncStorage.removeItem(LAST_PROFILE_ACCOUNT_KEY).catch(() => {});
        setProfile(null);
        setProfileStale(false);
        setBiometricLockActive(false);
        setStatus("signedOut");
        if (wasSignedIn) {
          try {
            router.replace("/welcome");
          } catch {
            // navigation not mounted yet — the index route redirects anyway
          }
        }
      }),
    [],
  );

  // Restore session on boot.
  useEffect(() => {
    (async () => {
      try {
        const stored = await AsyncStorage.getItem(WORKSPACE_KEY);
        const api = client();
        let me: Profile | null = null;
        let stale = false;
        try {
          me = await api.me();
          cacheProfile(me);
        } catch (err) {
          // Offline / server trouble on cold start: if this device still
          // holds a refresh token and the failure wasn't the server
          // rejecting it, stay signed in on the last known profile so the
          // golfer can keep scoring offline. me() is retried once the
          // connection returns (see the effect below).
          const hasRefresh = !!(await secureTokenStore.getRefreshToken().catch(() => null));
          if (hasRefresh && !(await isAuthFailure(err))) {
            me = await readCachedProfile();
            stale = me != null;
          }
        }
        if (me) {
          bindSessionState(me.id);
          setProfile(me);
          setProfileStale(stale);
          const allowed = allowedWorkspaces(me.account_type, me.is_tournament_scorer);
          setWorkspace(resolveInitialWorkspace(me.account_type, stored, allowed));

          const [biometricEnabled, hardware] = await Promise.all([
            isBiometricEnabled(),
            LocalAuthentication.hasHardwareAsync()
              .then((ok) => (ok ? LocalAuthentication.isEnrolledAsync() : false))
              .catch(() => false),
          ]);
          setBiometricLockActive(biometricEnabled && hardware);

          setStatus("signedIn");
          if (await isPushEnabled()) registerForPushNotifications().catch(() => {});
        } else {
          setStatus("signedOut");
        }
      } catch {
        setStatus("signedOut");
      }
    })();
  }, []);

  // A session restored from the cached profile re-validates against the
  // server as soon as the connection is back.
  useEffect(() => {
    if (!profileStale || status !== "signedIn") return;
    let cancelled = false;
    let inFlight = false;
    const attempt = async () => {
      if (inFlight || cancelled) return;
      inFlight = true;
      try {
        const me = await client().me();
        if (cancelled) return;
        cacheProfile(me);
        bindSessionState(me.id);
        setProfile(me);
        setProfileStale(false);
      } catch {
        // still offline, or the session expired (onSessionExpired handles that)
      } finally {
        inFlight = false;
      }
    };
    const unsubscribe = NetInfo.addEventListener((net) => {
      if (net.isConnected) void attempt();
    });
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [profileStale, status]);

  const unlockBiometric = useCallback(() => setBiometricLockActive(false), []);

  const applyProfile = useCallback(async (p: Profile) => {
    cacheProfile(p);
    bindSessionState(p.id);
    setProfile(p);
    setProfileStale(false);
    const allowed = allowedWorkspaces(p.account_type, p.is_tournament_scorer);
    const stored = await AsyncStorage.getItem(WORKSPACE_KEY);
    setWorkspace(resolveInitialWorkspace(p.account_type, stored, allowed));
    setStatus("signedIn");
    if (await isPushEnabled()) registerForPushNotifications().catch(() => {});
  }, []);

  const login = useCallback(
    async (email: string, password: string) => {
      await client().login({ email, password });
      const me = await client().me();
      await applyProfile(me);
      return me;
    },
    [applyProfile],
  );

  const activateAccount = useCallback(
    async (activationToken: string, password: string) => {
      await client().completeActivation(activationToken, password);
      const me = await client().me();
      await applyProfile(me);
      return me;
    },
    [applyProfile],
  );

  const register = useCallback(
    async (input: { email: string; password: string; first_name: string; last_name: string }) => {
      await client().register(input);
      const me = await client().me();
      await applyProfile(me);
      return me;
    },
    [applyProfile],
  );

  const guestSignIn = useCallback(async (invitationCode?: string) => {
    await client().guestSignIn(invitationCode);
    const me = await client().me();
    await applyProfile(me);
    return me;
  }, [applyProfile]);

  const loginWithGoogle = useCallback(
    async (idToken: string, opts?: { accepted_terms?: boolean }) => {
      await client().loginWithGoogle(idToken, opts);
      const me = await client().me();
      await applyProfile(me);
      return me;
    },
    [applyProfile],
  );

  const loginWithApple = useCallback(
    async (input: {
      id_token: string;
      email?: string;
      first_name?: string;
      last_name?: string;
      accepted_terms?: boolean;
    }) => {
      await client().loginWithApple(input);
      const me = await client().me();
      await applyProfile(me);
      return me;
    },
    [applyProfile],
  );

  const logout = useCallback(async () => {
    try {
      await unregisterDevicePush().catch(() => {});
      await signOutOfGoogle().catch(() => {});
      // Clears the stored tokens even when the server call fails; a failed
      // server-side revoke must not keep the user signed in locally.
      await client().logout().catch(() => {});
    } finally {
      // Local sign-out always completes, whatever the network did.
      await resetSessionState().catch(() => {});
      await AsyncStorage.removeItem(WORKSPACE_KEY).catch(() => {});
      await AsyncStorage.removeItem(LAST_PROFILE_ACCOUNT_KEY).catch(() => {});
      setProfile(null);
      setProfileStale(false);
      setBiometricLockActive(false);
      setStatus("signedOut");
    }
  }, []);

  const switchWorkspace = useCallback(async (w: WorkspaceId) => {
    setWorkspace(w);
    await AsyncStorage.setItem(WORKSPACE_KEY, w);
  }, []);

  const refreshProfile = useCallback(async () => {
    const me = await client().me().catch(() => null);
    if (me) {
      cacheProfile(me);
      setProfile(me);
      setProfileStale(false);
    }
    return me;
  }, []);

  const value = useMemo<AuthSession>(
    () => ({
      status,
      profile,
      profileStale,
      workspace,
      biometricLockActive,
      unlockBiometric,
      switchWorkspace,
      login,
      activateAccount,
      register,
      loginWithGoogle,
      loginWithApple,
      guestSignIn,
      logout,
      refreshProfile,
    }),
    [
      status,
      profile,
      profileStale,
      workspace,
      biometricLockActive,
      unlockBiometric,
      switchWorkspace,
      login,
      activateAccount,
      register,
      loginWithGoogle,
      loginWithApple,
      guestSignIn,
      logout,
      refreshProfile,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthSession {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
