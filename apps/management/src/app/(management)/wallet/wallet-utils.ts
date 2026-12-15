import type { Account } from "@/api/schemas/accounts.schema";

export function formatCurrency(amount?: number | null, currency?: string | null): string {
  const value = amount ?? 0;
  try {
    return new Intl.NumberFormat("en-NG", {
      style: "currency",
      currency: currency ?? "NGN",
    }).format(value);
  } catch {
    return `${value.toFixed(2)} ${currency ?? "NGN"}`;
  }
}

export function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-GB", { dateStyle: "long", timeStyle: "short" });
}

export function accountDisplayName(account: Account | null | undefined): string {
  if (!account) return "—";
  const parts = [account.firstName, account.middleName, account.lastName].filter(Boolean);
  if (parts.length > 0) return parts.join(" ");
  return account.username ?? account.email ?? "—";
}

export function truncateId(id?: string | null): string {
  if (!id) return "—";
  return id.length > 12 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id;
}