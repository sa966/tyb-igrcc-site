import { permanentRedirect } from "next/navigation";

/** Old URL (store listings may still link here) — the terms now live at /terms. */
export default function TermsRedirect() {
  permanentRedirect("/terms");
}
