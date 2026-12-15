/**
 * The live-updates socket address. NEXT_PUBLIC_WS_URL may be absolute
 * (https://host/ws) or a path (/ws): a path is resolved against the address
 * the console was opened on, so the same build works on every domain.
 */
export function websocketUrl(): string | undefined {
  const value = process.env.NEXT_PUBLIC_WS_URL;
  if (!value || !value.startsWith("/") || typeof window === "undefined") return value;
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${window.location.host}${value}`;
}
