import Constants from "expo-constants";

/**
 * Where the payment page sends the golfer back to. The scheme is the app's own
 * (`tyb` for the live app, `tybstaging` for the staging app), so with both
 * installed the right one opens after paying.
 */
export const PAYMENT_RETURN_URL = `${
  (Array.isArray(Constants.expoConfig?.scheme) ? Constants.expoConfig?.scheme[0] : Constants.expoConfig?.scheme) || "tyb"
}://payment`;
