import type { ConfigContext, ExpoConfig } from "expo/config";

/**
 * app.json is the production app. APP_VARIANT=staging (the "staging" and
 * "staging-apk" EAS profiles) builds a separate "TYB Staging" app against the
 * staging backend: its own Android package, so it installs next to the live
 * app instead of replacing it. It still updates over the air, on its own
 * "staging" channel (same project and runtime version as production).
 *
 * Firebase: google-services.staging.json is the production file with the
 * package renamed, so the build compiles and push registers against the same
 * Firebase project. Register com.tyb.igcc.staging in Firebase (and a Google
 * sign-in OAuth client for it) to get a file of its own.
 */
const STAGING_PACKAGE = "com.tyb.igcc.staging";

export default ({ config }: ConfigContext): ExpoConfig => {
  if (process.env.APP_VARIANT !== "staging") return config as ExpoConfig;
  const production = config.android;
  return {
    ...config,
    name: "TYB Staging",
    // Its own link scheme, so paying in the browser returns to this app and not
    // to the live app installed beside it.
    scheme: "tybstaging",
    android: {
      ...production,
      package: STAGING_PACKAGE,
      googleServicesFile: "./google-services.staging.json",
      // The Google sign-in redirect scheme is the package id.
      intentFilters: (production?.intentFilters ?? []).map((filter) => ({
        ...filter,
        data: [filter.data ?? []].flat().map((d) =>
          d.scheme === "com.tyb.igcc" ? { ...d, scheme: STAGING_PACKAGE } : d,
        ),
      })),
    },
  } as ExpoConfig;
};
