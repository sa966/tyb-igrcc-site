/** Formats a currency amount, tolerating null/invalid input with a fallback instead of throwing. */
export function formatCurrencySafe(
  amount?: number | null,
  currency: string = "NGN",
  options?: { locale?: string; fallback?: string },
): string {
  const { locale = "en-US", fallback = "—" } = options ?? {};
  if (typeof amount !== "number" || Number.isNaN(amount)) return fallback;
  try {
    return new Intl.NumberFormat(locale, {
      style: "currency",
      currency,
      currencyDisplay: "symbol",
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}
