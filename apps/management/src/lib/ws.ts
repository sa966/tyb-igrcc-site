/**
 * Minimal client for the backend's realtime WebSocket endpoint
 * (`wss://<host>/ws`, signed in by the session cookie; mounted outside the `/api/v1` prefix --
 * see src/modules/websocket/router.py). Mirrors the Dart
 * RealtimeWebSocketClient the mobile app already uses (connect once,
 * subscribe/unsubscribe by channel name, receive JSON frames), so the web
 * admin app can listen to the exact same broadcasts (e.g.
 * `round:{roundId}:scores`) mobile score submissions already publish to.
 */

export type ConnectionStatus = "idle" | "connecting" | "open" | "closed" | "error";

export type RealtimeMessage = Record<string, unknown>;

export function getWsUrl(): string {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
  const url = new URL("/ws", new URL(base, window.location.origin));
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.href;
}

export class RealtimeSocket {
  private socket: WebSocket | null = null;
  private messageListeners = new Set<(message: RealtimeMessage) => void>();
  private statusListeners = new Set<(status: ConnectionStatus) => void>();
  private status: ConnectionStatus = "idle";
  private pendingSubscribes: string[] = [];

  connect() {
    if (this.socket) return;
    this.setStatus("connecting");
    let socket: WebSocket;
    try {
      socket = new WebSocket(getWsUrl());
    } catch {
      this.setStatus("error");
      return;
    }
    this.socket = socket;

    socket.onopen = () => {
      this.setStatus("open");
      for (const channel of this.pendingSubscribes) {
        this.send({ type: "subscribe", channel });
      }
      this.pendingSubscribes = [];
    };
    socket.onclose = () => {
      this.socket = null;
      this.setStatus("closed");
    };
    socket.onerror = () => {
      this.setStatus("error");
    };
    socket.onmessage = (event) => {
      try {
        const decoded = JSON.parse(event.data);
        if (decoded && typeof decoded === "object") {
          this.messageListeners.forEach((listener) => listener(decoded));
        }
      } catch {
        // Ignore non-JSON frames.
      }
    };
  }

  subscribe(channel: string) {
    if (this.status === "open") {
      this.send({ type: "subscribe", channel });
    } else {
      this.pendingSubscribes.push(channel);
    }
  }

  unsubscribe(channel: string) {
    this.pendingSubscribes = this.pendingSubscribes.filter((c) => c !== channel);
    if (this.status === "open") {
      this.send({ type: "unsubscribe", channel });
    }
  }

  onMessage(listener: (message: RealtimeMessage) => void) {
    this.messageListeners.add(listener);
    return () => this.messageListeners.delete(listener);
  }

  onStatusChange(listener: (status: ConnectionStatus) => void) {
    this.statusListeners.add(listener);
    listener(this.status);
    return () => this.statusListeners.delete(listener);
  }

  close() {
    const socket = this.socket;
    this.socket = null;
    this.pendingSubscribes = [];
    if (socket) {
      try {
        socket.close();
      } catch {
        // Ignore.
      }
    }
    this.setStatus("closed");
  }

  private send(payload: Record<string, unknown>) {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) return;
    try {
      this.socket.send(JSON.stringify(payload));
    } catch {
      // Ignore send failures.
    }
  }

  private setStatus(status: ConnectionStatus) {
    this.status = status;
    this.statusListeners.forEach((listener) => listener(status));
  }
}
