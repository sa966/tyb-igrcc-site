/** Pull the backend's own message out of an HTTP error response. The API
 *  returns {message, code, field?} (or a plain string), but axios rethrows
 *  as "Request failed with status code 409" — which is exactly why server
 *  errors look ambiguous. Returns null when there's no usable server copy. */
/** Server text a golfer must never see: HTML error pages (a proxy's
 *  "502 Bad Gateway"), stack traces, raw SQL/driver errors and other dumps. */
const UNSAFE_TEXT =
  /<\s*(!doctype|html|head|body|center|h1|title|pre)\b|Traceback \(most recent call last\)|\bat [\w.$]+ \(|asyncpg|psycopg|SELECT .* FROM|Request failed with status code|Network Error|Internal Server Error|Bad Gateway|Gateway Time-?out|Service Unavailable|nginx|timeout of \d+ms exceeded/i;

function safe(text: unknown): string | null {
  if (typeof text !== "string") return null;
  const t = text.trim();
  return t && t.length <= 300 && !UNSAFE_TEXT.test(t) ? t : null;
}

/** Plain words for failures that carry no usable message. */
function statusMessage(e: unknown): string | null {
  const err = e as { response?: { status?: number }; request?: unknown; code?: string; message?: string } | null;
  if (!err || typeof err !== "object") return null;
  const status = err.response?.status;
  if (status === 502 || status === 503 || status === 504) return "We're having trouble right now. Please try again in a moment.";
  if (status === 429) return "Too many tries. Wait a moment and try again.";
  if (!err.response && (err.request || err.code === "ERR_NETWORK" || err.message === "Network Error"))
    return "Can't connect. Check your internet and try again.";
  if (err.code === "ECONNABORTED") return "That took too long. Please try again.";
  return null;
}

function readServerMessage(data: unknown): string | null {
  if (typeof data === "string") return safe(data);
  if (!data || typeof data !== "object") return null;
  const o = data as Record<string, unknown>;
  for (const key of ["message", "detail"]) {
    const v = safe(o[key]);
    if (v) return v;
  }
  const nested = o.data;
  if (nested && typeof nested === "object") return readServerMessage(nested);
  return null;
}

/** Best-effort server-side reason for a thrown value, or null. */
export function serverErrorMessage(e: unknown): string | null {
  if (!e || typeof e !== "object") return null;
  const response = (e as { response?: { data?: unknown } }).response;
  return response ? readServerMessage(response.data) : null;
}

/** Best-effort human-readable reason from a thrown value, for appending to
 *  user-facing error copy. Prefers the backend's actual message when one is
 *  attached to the error. Kept short — this is a diagnostic hint, not a
 *  replacement for the friendly message it's appended to. */
export function describeError(e: unknown): string {
  return errorText(e, "Something went wrong. Please try again.");
}

/** What to tell the golfer about a failure: the server's own message when
 *  it is fit to show, plain words for outages and lost connections, else
 *  `fallback`. Never raw HTML, stack traces or status codes. */
export function errorText(e: unknown, fallback: string): string {
  return serverErrorMessage(e) ?? statusMessage(e) ?? (e instanceof Error ? safe(e.message) : null) ?? fallback;
}

function readServerField(data: unknown, key: string): unknown {
  if (!data || typeof data !== "object") return undefined;
  const o = data as Record<string, unknown>;
  if (o[key] !== undefined) return o[key];
  for (const nested of [o.detail, o.data]) {
    const v = readServerField(nested, key);
    if (v !== undefined) return v;
  }
  return undefined;
}

/** The backend's machine-readable error code (`code`), if any. */
export function serverErrorCode(e: unknown): string | null {
  const data = (e as { response?: { data?: unknown } } | null)?.response?.data;
  const code = readServerField(data, "code");
  return typeof code === "string" && code ? code : null;
}

/** The form field the backend blamed (`field`, a name or a list of names), if any. */
export function serverErrorField(e: unknown): string | null {
  const data = (e as { response?: { data?: unknown } } | null)?.response?.data;
  const field = readServerField(data, "field");
  const first = Array.isArray(field) ? field[0] : field;
  return typeof first === "string" && first ? first : null;
}

/** Names the backend listed as the reason for an error (e.g. players who
 *  can't join a Ladies' morning tee time). */
function serverErrorNames(e: unknown): string[] {
  const data = (e as { response?: { data?: unknown } } | null)?.response?.data;
  for (const key of ["player_names", "players", "names"]) {
    const v = readServerField(data, key);
    if (Array.isArray(v)) {
      const names = v
        .map((x) =>
          typeof x === "string"
            ? x
            : x && typeof x === "object"
              ? String((x as { name?: unknown }).name ?? [(x as { first_name?: unknown }).first_name, (x as { last_name?: unknown }).last_name].filter(Boolean).join(" "))
              : "",
        )
        .map((s) => s.trim())
        .filter(Boolean);
      if (names.length) return names;
    }
  }
  return [];
}

function joinNames(names: string[]): string {
  return names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** Friendly copy for the Ladies' morning booking refusals, or null when the
 *  error is something else. */
export function ladiesMorningErrorMessage(e: unknown): string | null {
  switch (serverErrorCode(e)) {
    case "gender_required":
      return "Ladies' morning is for women. Add your gender in your profile to book this tee time.";
    case "ladies_only":
      return "This tee time is reserved for Ladies' morning.";
    case "ladies_only_players": {
      const names = serverErrorNames(e);
      if (names.length === 0) return "One of your players isn't registered as a woman, so they can't join Ladies' morning.";
      return names.length === 1
        ? `${names[0]} isn't registered as a woman, so they can't join Ladies' morning.`
        : `${joinNames(names)} aren't registered as women, so they can't join Ladies' morning.`;
    }
    case "ladies_only_guests":
      return "Ladies' morning is for women. Confirm all your guests are women to book this tee time.";
    case "player_already_booked": {
      const names = serverErrorNames(e);
      if (names.length === 0) return "One of your players already has a booking that day (one booking per player per day).";
      return `${joinNames(names)} ${names.length === 1 ? "already has" : "already have"} a booking that day (one booking per player per day). Remove ${names.length === 1 ? "them" : "those players"} to continue.`;
    }
    default:
      return null;
  }
}
