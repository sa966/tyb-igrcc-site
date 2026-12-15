import { Platform } from "react-native";
import { router } from "expo-router";
import * as Application from "expo-application";
import Constants, { ExecutionEnvironment } from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import { client } from "./client";
import { getInstallationId } from "./installation-id";
import { openNotificationTarget } from "./notification-routes";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

const ANDROID_CHANNEL_ID = "default";

let registeredInstallationId: string | null = null;
let setupInFlight: Promise<void> | null = null;

/** True when running inside Expo Go, where native device tokens are unusable. */
function isExpoGo(): boolean {
  return (
    Constants.executionEnvironment === ExecutionEnvironment.StoreClient
  );
}

async function ensureAndroidChannel(): Promise<void> {
  if (Platform.OS !== "android") return;
  const existing = await Notifications.getNotificationChannelsAsync();
  if (!existing.some((channel) => channel.id === ANDROID_CHANNEL_ID)) {
    await Notifications.setNotificationChannelAsync(ANDROID_CHANNEL_ID, {
      name: "TYB Golf",
      importance: Notifications.AndroidImportance.HIGH,
      vibrationPattern: [0, 250, 250, 250],
    });
  }
}

async function ensurePermission(): Promise<boolean> {
  const current = await Notifications.getPermissionsAsync();
  if (current.granted) return true;
  const requested = await Notifications.requestPermissionsAsync();
  return requested.granted;
}

async function fetchDevicePushToken(): Promise<string | null> {
  try {
    const token = await Notifications.getDevicePushTokenAsync();
    if (typeof token.data === "string") return token.data;
  } catch {
    // token unavailable (simulator, Expo Go, missing credentials)
  }
  return null;
}

/**
 * Register the current device with the backend for FCM (Android) / APNs (iOS)
 * push delivery. Safe to call repeatedly; a single registration is kept per
 * app install and updates are skipped when nothing changed.
 */
export function registerForPushNotifications(): Promise<void> {
  if (Platform.OS === "web" || isExpoGo() || !Device.isDevice) {
    return Promise.resolve();
  }
  setupInFlight ??= (async () => {
    try {
      if (!(await ensurePermission())) return;
      await ensureAndroidChannel();
      const pushToken = await fetchDevicePushToken();
      const installationId = await getInstallationId();
      if (!pushToken || !installationId) return;

      if (registeredInstallationId === installationId) return;
      registeredInstallationId = installationId;

      await client().registerDeviceToken({
        installation_id: installationId,
        push_token: pushToken,
        platform: Platform.OS as "android" | "ios" | "web",
        token_type: "push",
        app_version: Application.nativeApplicationVersion ?? undefined,
        build_version: Application.nativeBuildVersion ?? undefined,
        device_name: Device.modelName ?? undefined,
        device_model: Device.modelName ?? undefined,
        os_name: Device.osName ?? undefined,
        os_version: Device.osVersion ?? undefined,
        manufacturer: Device.manufacturer ?? undefined,
        is_physical_device: Device.isDevice,
      });
    } finally {
      setupInFlight = null;
    }
  })();
  return setupInFlight;
}

/** The signed-in account taps are routed for (null = signed out). */
let tapAccountId: string | null = null;
let tapListenerRegistered = false;
let coldStartConsumed = false;
/** Notification ids already routed — the live listener and the cold-start
 *  lookup can both report the same launch tap. */
const handledTapIds = new Set<string>();

/** Tell the tap handler which account is signed in (null on sign-out).
 *  Taps are ignored while signed out, and taps addressed to a different
 *  account (payload `account_id`) are dropped. */
export function setNotificationTapAccount(accountId: string | null): void {
  tapAccountId = accountId;
}

function handleTapResponse(response: Notifications.NotificationResponse) {
  if (!tapAccountId) return; // not signed in — nothing to route into
  const id = response.notification.request.identifier;
  if (id) {
    if (handledTapIds.has(id)) return;
    handledTapIds.add(id);
  }
  const data = response.notification.request.content.data as Record<string, unknown> | undefined;
  const target = data?.account_id;
  if (typeof target === "string" && target && target !== tapAccountId) return; // someone else's notification
  const type = typeof data?.type === "string" ? data.type : undefined;
  const actionUrl = typeof data?.action_url === "string" ? data.action_url : null;
  void openNotificationTarget({ type, data, action_url: actionUrl }).then((handled) => {
    if (handled) return;
    // Nowhere specific to go: show the message itself when we know which
    // notification it was, otherwise the inbox.
    const nid = data?.notification_id;
    router.push(
      (typeof nid === "string" && nid
        ? `/player/notification-detail?id=${encodeURIComponent(nid)}`
        : "/player/notifications") as never,
    );
  });
}

/**
 * Deep-link a tapped push notification to its screen — covers both the
 *  foreground/background case (listener fires live) and cold start (app was
 *  killed, launched by tapping the notification), matching the routing the
 *  in-app notification list already does on tap.
 *
 *  Round-scoped notifications (invitation/update/score) deeplink straight
 *  into the round via `handleRoundNotification`; everything else falls back
 *  to `destinationForNotificationType`. Call once a session is signed in
 *  (after `setNotificationTapAccount`) — the round deeplink needs a session
 *  to fetch the round. Safe to call again: the listener registers once, and
 *  the cold-start response is consumed once per process.
 */
export function registerNotificationTapHandler(): void {
  if (!tapListenerRegistered) {
    tapListenerRegistered = true;
    Notifications.addNotificationResponseReceivedListener(handleTapResponse);
  }
  if (coldStartConsumed) return;
  coldStartConsumed = true;
  Notifications.getLastNotificationResponseAsync().then(
    (response) => {
      if (!response) return;
      // Consume it so a later re-registration (or a reload) never replays it.
      Notifications.clearLastNotificationResponseAsync().catch(() => {});
      handleTapResponse(response);
    },
    () => {},
  );
}

/** De-register the device token (on logout or when the user disables push).
 *  Recomputes the installation id when this session never registered, so a
 *  token left behind by an earlier session is still cleaned up. */
export async function unregisterDevicePush(): Promise<void> {
  let installationId = registeredInstallationId;
  if (!installationId) installationId = await getInstallationId();
  registeredInstallationId = null;
  if (!installationId) return;
  try {
    await client().unregisterDeviceToken({
      installation_id: installationId,
      token_type: "push",
    });
  } catch {
    // best effort — token will be invalidated when the session expires
  }
}
