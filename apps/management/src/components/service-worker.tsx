"use client";

import { useEffect } from "react";

/** Registers /sw.js so the admin can be installed as an app. */
export function ServiceWorker() {
  useEffect(() => {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    }
  }, []);
  return null;
}
