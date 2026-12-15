import type { Profile, ProfileUpdate } from "@tyb/schema";
import { client } from "./client";

export type Gender = "female" | "male";

export const GENDER_OPTIONS: { value: Gender; label: string }[] = [
  { value: "female", label: "Female" },
  { value: "male", label: "Male" },
];

/** The profile's recorded gender, or null when it hasn't been set. */
export function profileGender(profile: Profile | null | undefined): Gender | null {
  const raw = (profile as { gender?: string | null } | null | undefined)?.gender;
  const g = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  return g === "female" || g === "male" ? g : null;
}

/** Save the golfer's gender on their profile (PATCH /accounts/me/). */
export function saveGender(gender: Gender) {
  const patch: ProfileUpdate & { gender: Gender } = { gender };
  return client().updateProfile(patch);
}

/** Tee-time fields for Ladies' morning and other price bands. */
export function slotBand(slot: unknown): { womenOnly: boolean; label: string | null } {
  const s = (slot ?? {}) as { women_only?: boolean | null; band_label?: string | null };
  const label = typeof s.band_label === "string" && s.band_label.trim() ? s.band_label.trim() : null;
  return { womenOnly: s.women_only === true, label };
}
