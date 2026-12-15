/**
 * The API's wire contract is snake_case by default (see apps/api
 * `serialize_response`); only some routes opt into camelCase. Admin schemas
 * are written in camelCase, so responses from snake_case routes need
 * converting before they hit zod — otherwise required fields parse as
 * missing. Mirrors the backend's own `snake_to_camel` key conversion.
 */
function snakeToCamel(key: string): string {
  const parts = key.split("_");
  return parts[0] + parts.slice(1).map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join("");
}

export function toCamelCaseDeep<T = unknown>(value: unknown): T {
  if (Array.isArray(value)) {
    return value.map((item) => toCamelCaseDeep(item)) as unknown as T;
  }
  if (value !== null && typeof value === "object" && !(value instanceof Date)) {
    const result: Record<string, unknown> = {};
    for (const [key, val] of Object.entries(value as Record<string, unknown>)) {
      result[snakeToCamel(key)] = toCamelCaseDeep(val);
    }
    return result as unknown as T;
  }
  return value as T;
}
