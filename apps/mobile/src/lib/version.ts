/** True when `current` ("1.1.1") is an older version than `minimum` ("1.2.0").
 *  Blank or unparseable versions never block. */
export function isBelowVersion(current: string | null | undefined, minimum: string | null | undefined): boolean {
  const parse = (v: string) => v.split(".").map((part) => Number.parseInt(part, 10));
  if (!current || !minimum) return false;
  const a = parse(current.trim());
  const b = parse(minimum.trim());
  if (a.some(Number.isNaN) || b.some(Number.isNaN)) return false;
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    const x = a[i] ?? 0;
    const y = b[i] ?? 0;
    if (x !== y) return x < y;
  }
  return false;
}
