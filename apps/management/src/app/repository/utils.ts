"use client";

import { format } from "date-fns";

export function formatDate(value?: string | null, formatStr = "d MMM yyyy") {
  if (!value) return "—";
  try {
    return format(new Date(value), formatStr);
  } catch {
    return "—";
  }
}

export function formatName(...parts: Array<string | null | undefined>) {
  const name = parts.filter(Boolean).join(" ");
  return name || "Unknown golfer";
}

/** Handicaps can arrive as numbers or numeric strings. */
export function numberOrDash(value?: number | string | null, digits = 1) {
  const n = typeof value === "string" ? Number.parseFloat(value) : value;
  return n === null || n === undefined || Number.isNaN(n) ? "—" : n.toFixed(digits);
}
