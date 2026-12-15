import { appConfig } from "@tyb/config";
import { configureClient, getClient } from "@tyb/api-client";
import Constants from "expo-constants";
import * as Device from "expo-device";
import { secureTokenStore } from "./token-store";
import { getInstallationId } from "./installation-id";

let bootstrapped = false;

/** Configure the shared API client once at app boot. */
export function bootstrapClient() {
  if (bootstrapped) return;
  bootstrapped = true;
  const api = configureClient(secureTokenStore, appConfig.apiUrl);
  // Identifies this phone on its sessions (the admin Sessions list).
  const deviceId = getInstallationId().catch(() => null);
  api.http.interceptors.request.use(async (config) => {
    const id = await deviceId;
    if (id) config.headers["X-Device-Id"] = id;
    if (Device.modelName) config.headers["X-Device-Name"] = Device.modelName;
    const version = Constants.expoConfig?.version;
    if (version) config.headers["X-App-Version"] = version;
    return config;
  });
}

/** Convenience accessor; initializes with defaults if not bootstrapped. */
export function client() {
  bootstrapClient();
  return getClient();
}
