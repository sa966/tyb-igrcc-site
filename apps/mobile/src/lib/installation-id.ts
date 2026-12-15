import { Platform } from "react-native";
import * as Application from "expo-application";

/** Stable id for this phone (Android ID / iOS vendor id), or null. */
export async function getInstallationId(): Promise<string | null> {
  try {
    if (Platform.OS === "android") {
      return await Application.getAndroidId();
    }
    if (Platform.OS === "ios") {
      return await Application.getIosIdForVendorAsync();
    }
  } catch {
    // fall through
  }
  return null;
}
