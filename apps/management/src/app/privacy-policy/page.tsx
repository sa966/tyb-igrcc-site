import { permanentRedirect } from "next/navigation";

/** Old URL (store listings may still link here) — the policy now lives at /privacy. */
export default function PrivacyPolicyRedirect() {
  permanentRedirect("/privacy");
}
