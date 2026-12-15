import * as SecureStore from "expo-secure-store";
import * as Device from "expo-device";
import AsyncStorage from "@react-native-async-storage/async-storage";
import type { TokenStore } from "@tyb/api-client";
import type { TokenPair } from "@tyb/schema";

const ACCESS_KEY = "tyb.access_token";
const REFRESH_KEY = "tyb.refresh_token";
/** Set once existing keychain items have been rewritten with
 *  AFTER_FIRST_UNLOCK (expo-secure-store's update path keeps an item's
 *  original accessibility, so it has to be delete + re-add). */
const ACCESSIBILITY_MIGRATED_KEY = "tyb.token_store.after_first_unlock.v1";

/**
 * AFTER_FIRST_UNLOCK so background work — the watch relay answering the
 * watch, push-driven fetches, token refresh — can read the tokens while the
 * phone is locked. The default (WHEN_UNLOCKED) makes every such call fail.
 */
const SECURE_OPTIONS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK,
};

interface Backend {
  kind: "secure" | "async";
  get(key: string): Promise<string | null>;
  set(key: string, value: string): Promise<void>;
  remove(key: string): Promise<void>;
}

const secureBackend: Backend = {
  kind: "secure",
  get: (key) => SecureStore.getItemAsync(key, SECURE_OPTIONS),
  async set(key, value) {
    // Delete first so the item is (re)created with SECURE_OPTIONS'
    // accessibility — an in-place update would keep the old attribute.
    await SecureStore.deleteItemAsync(key, SECURE_OPTIONS);
    await SecureStore.setItemAsync(key, value, SECURE_OPTIONS);
  },
  remove: (key) => SecureStore.deleteItemAsync(key, SECURE_OPTIONS),
};

const asyncBackend: Backend = {
  kind: "async",
  get: (key) => AsyncStorage.getItem(key),
  set: (key, value) => AsyncStorage.setItem(key, value),
  remove: (key) => AsyncStorage.removeItem(key),
};

/** Unsigned dev/simulator builds may lack the keychain entitlement; only
 *  they may keep tokens in (unencrypted) AsyncStorage. */
function plaintextAllowed(): boolean {
  return __DEV__ || !Device.isDevice;
}

/** One-time housekeeping for the chosen backend: older builds silently fell
 *  back to AsyncStorage per call, and wrote keychain items WHEN_UNLOCKED. */
async function migrate(backend: Backend): Promise<void> {
  if (backend.kind !== "secure") return;
  for (const key of [ACCESS_KEY, REFRESH_KEY]) {
    // Tokens a previous build stranded in AsyncStorage move into the keychain.
    const stray = await AsyncStorage.getItem(key).catch(() => null);
    if (stray != null) {
      if ((await backend.get(key)) == null) await backend.set(key, stray);
      await AsyncStorage.removeItem(key).catch(() => {});
    }
  }
  if ((await AsyncStorage.getItem(ACCESSIBILITY_MIGRATED_KEY).catch(() => null)) == null) {
    for (const key of [ACCESS_KEY, REFRESH_KEY]) {
      const value = await backend.get(key);
      if (value != null) await backend.set(key, value);
    }
    await AsyncStorage.setItem(ACCESSIBILITY_MIGRATED_KEY, "1").catch(() => {});
  }
}

let backendPromise: Promise<Backend> | null = null;

/**
 * Pick the storage backend once per process and use it for every read and
 * write: SecureStore when available; AsyncStorage only in dev/simulator
 * builds. There is deliberately no per-call fallback — a keychain error
 * surfaces as a thrown error instead of quietly writing tokens somewhere
 * else (which left reads and writes split across two stores).
 */
function backend(): Promise<Backend> {
  backendPromise ??= (async () => {
    const available = await SecureStore.isAvailableAsync().catch(() => false);
    if (available) {
      await migrate(secureBackend).catch((e) => {
        console.warn("TYB token store migration failed", e);
      });
      return secureBackend;
    }
    if (plaintextAllowed()) {
      console.warn("TYB SecureStore unavailable — dev/simulator build, using AsyncStorage for tokens");
      return asyncBackend;
    }
    throw new Error("Secure token storage is unavailable on this device");
  })();
  // A failed selection may be retried on the next call.
  backendPromise.catch(() => {
    backendPromise = null;
  });
  return backendPromise;
}

export const secureTokenStore: TokenStore = {
  async getAccessToken() {
    return (await backend()).get(ACCESS_KEY);
  },
  async getRefreshToken() {
    return (await backend()).get(REFRESH_KEY);
  },
  async setTokens(tokens: TokenPair) {
    const b = await backend();
    await b.set(ACCESS_KEY, tokens.access_token);
    await b.set(REFRESH_KEY, tokens.refresh_token);
  },
  async clear() {
    const b = await backend();
    await Promise.all([b.remove(ACCESS_KEY), b.remove(REFRESH_KEY)]);
  },
};
