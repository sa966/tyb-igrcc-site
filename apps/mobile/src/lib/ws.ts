import { appConfig } from "@tyb/config";
import { client } from "./client";
import { secureTokenStore } from "./token-store";

export type WsEvent =
  | { type: "round_scores_update"; timestamp?: string; roundId?: string; round?: unknown }
  | { type: "dashboard_update"; timestamp?: string; sections?: string[]; data?: Record<string, unknown> }
  | { type: "dashboard_section_update"; timestamp?: string; section?: string; data?: unknown }
  | { type: string; [k: string]: unknown };

export interface ScoreSocketOptions {
  /** Supplies the access token for each (re)connect. Defaults to the stored
   *  access token — read fresh every time, never captured once, so a
   *  reconnect after a token refresh doesn't keep presenting an expired one. */
  getToken?: () => Promise<string | null>;
  url?: string;
  onEvent?: (event: WsEvent) => void;
  onStateChange?: (state: "connecting" | "open" | "closed") => void;
}

/** Close code the backend uses when it rejects the socket's token. */
const POLICY_VIOLATION = 1008;

/**
 * Resilient WebSocket client for TYB live channels.
 *
 * - Connects to `{wsUrl}?token=...`, fetching a fresh access token on every
 *   connect attempt.
 * - On close code 1008 (token rejected) refreshes the access token before
 *   reconnecting; stops for good once there is no session left to refresh.
 * - Reconnects with backoff; re-subscribes to previously joined channels.
 * - Usage (score slice):
 *   ```ts
 *   const ws = createScoreSocket({ onEvent: (e) => ... });
 *   ws.subscribe("round:abc:scores");
 *   ```
 */
export function createScoreSocket(options: ScoreSocketOptions) {
  const {
    getToken = () => secureTokenStore.getAccessToken(),
    url = appConfig.wsUrl,
    onEvent,
    onStateChange,
  } = options;

  let socket: WebSocket | null = null;
  let connecting = false;
  let closed = false;
  let retry = 0;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  const channels = new Set<string>();

  const setState = (s: "connecting" | "open" | "closed") => onStateChange?.(s);

  async function connect() {
    if (closed || socket || connecting) return;
    connecting = true;
    setState("connecting");
    let token: string | null = null;
    try {
      token = await getToken();
    } catch {
      token = null;
    }
    connecting = false;
    if (closed || socket) return;
    const wsUrl = `${url.replace(/\/$/, "")}?token=${encodeURIComponent(token ?? "")}`;
    let ws: WebSocket;
    try {
      ws = new WebSocket(wsUrl);
    } catch {
      scheduleReconnect();
      return;
    }
    socket = ws;

    ws.onopen = () => {
      retry = 0;
      setState("open");
      for (const ch of channels) send({ type: "subscribe", channel: ch });
    };
    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(String(evt.data)) as WsEvent;
        onEvent?.(data);
      } catch {
        // ignore malformed frames
      }
    };
    ws.onerror = () => ws.close();
    ws.onclose = (evt) => {
      if (socket === ws) socket = null;
      setState("closed");
      if (closed) return;
      if (evt?.code === POLICY_VIOLATION) {
        void (async () => {
          // Token rejected: refresh before trying again. No refresh token
          // left means the session is over — stop instead of looping.
          await client().refreshToken().catch(() => null);
          const stillSignedIn = await secureTokenStore.getRefreshToken().catch(() => null);
          if (!stillSignedIn) return;
          scheduleReconnect();
        })();
        return;
      }
      scheduleReconnect();
    };
  }

  function scheduleReconnect() {
    if (closed || retryTimer) return;
    retry += 1;
    const delay = Math.min(1000 * 2 ** retry, 15000);
    retryTimer = setTimeout(() => {
      retryTimer = null;
      void connect();
    }, delay);
  }

  function send(payload: unknown) {
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(payload));
    }
  }

  return {
    /** Subscribe to a channel (e.g. `round:<id>:scores`). */
    subscribe(channel: string) {
      channels.add(channel);
      send({ type: "subscribe", channel });
    },
    unsubscribe(channel: string) {
      channels.delete(channel);
      send({ type: "unsubscribe", channel });
    },
    /** Send a typed event frame (e.g. `location:update`) to the server. */
    emit(type: string, payload?: Record<string, unknown>) {
      send({ type, ...payload });
    },
    /** Begin connecting. */
    open() {
      closed = false;
      if (!socket) void connect();
    },
    close() {
      closed = true;
      if (retryTimer) clearTimeout(retryTimer);
      retryTimer = null;
      socket?.close();
      socket = null;
      channels.clear();
    },
    get isOpen() {
      return socket?.readyState === WebSocket.OPEN;
    },
  };
}
