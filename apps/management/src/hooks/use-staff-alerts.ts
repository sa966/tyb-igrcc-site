"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Cookies from "js-cookie";
import { toast } from "sonner";

import { COOKIE_KEYS } from "@/constants";
import { websocketUrl } from "@/lib/ws-url";

/** Fired on window for each new staff notification; the header bell refreshes on it. */
export const STAFF_ALERT_EVENT = "tyb:staff-alert";

type LiveNotification = {
  type?: string;
  title?: string;
  message?: string;
  timestamp?: string;
  action_url?: string | null;
};

const SOUND_URL = "/sounds/alert.mp3";
// Support notifications address requests as /support/<id>.
const toConsoleUrl = (url: string) => (url.startsWith("/support/") ? `/support-requests/${url.slice("/support/".length)}` : url);

/**
 * Live staff alerts (new support requests and replies, membership requests,
 * handicap requests, account deletions, payment issues): a toast with a link,
 * the alert sound, and a system notification when the console isn't in view.
 * Uses its own small socket so it runs on every console page.
 */
export function useStaffAlerts(enabled: boolean): void {
  const router = useRouter();

  useEffect(() => {
    const url = websocketUrl();
    if (!enabled || !url || typeof window === "undefined") return;

    const audio = new Audio(SOUND_URL);
    audio.preload = "auto";
    const seen = new Set<string>();
    let socket: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;
    let attempts = 0;
    let closed = false;

    // Browsers allow the notification prompt only after a user action.
    const askPermission = () => {
      if ("Notification" in window && Notification.permission === "default") {
        void Notification.requestPermission();
      }
    };
    window.addEventListener("click", askPermission, { once: true });

    const alert = (n: LiveNotification) => {
      const key = `${n.timestamp}|${n.title}|${n.message}`;
      if (seen.has(key)) return;
      seen.add(key);
      window.dispatchEvent(new CustomEvent(STAFF_ALERT_EVENT, { detail: n }));
      audio.currentTime = 0;
      void audio.play().catch(() => undefined);
      const link = n.action_url ? toConsoleUrl(n.action_url) : null;
      const open = () => {
        window.focus();
        if (link) router.push(link);
      };
      toast(n.title || "New notification", {
        description: n.message || undefined,
        duration: 10000,
        action: link ? { label: "Open", onClick: open } : undefined,
      });
      if (document.visibilityState !== "visible" && "Notification" in window && Notification.permission === "granted") {
        const system = new Notification(n.title || "New notification", { body: n.message || undefined, icon: "/icons/icon-192.png" });
        system.onclick = () => {
          open();
          system.close();
        };
      }
    };

    const connect = () => {
      if (closed || !Cookies.get(COOKIE_KEYS.ACCOUNT)) return;
      socket = new WebSocket(String(url));
      socket.onopen = () => {
        attempts = 0;
      };
      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data) as LiveNotification;
          if (data?.type === "notification") alert(data);
        } catch {
          // not a JSON message for us
        }
      };
      socket.onclose = () => {
        if (closed) return;
        attempts += 1;
        retry = setTimeout(connect, Math.min(30000, 1000 * 2 ** Math.min(attempts, 5)));
      };
    };
    connect();

    return () => {
      closed = true;
      window.removeEventListener("click", askPermission);
      if (retry) clearTimeout(retry);
      socket?.close();
    };
  }, [enabled, router]);
}
