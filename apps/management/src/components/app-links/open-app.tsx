"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

import { ANDROID_PACKAGE, APP_SCHEME, type StoreLinks } from "@/lib/app-links";

type Platform = "ios" | "android" | "other";

function detectPlatform(): Platform {
  const ua = navigator.userAgent;
  if (/android/i.test(ua)) return "android";
  if (/iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) return "ios";
  return "other";
}

/** Deep link to `target` in the installed app. Android's intent:// URL falls
 *  back to the Play Store by itself when the app isn't installed. */
function appHref(platform: Platform, target: string, stores: StoreLinks): string {
  const rest = target.replace(/^\/+/, "");
  if (platform === "android") {
    return `intent://${rest}#Intent;scheme=${APP_SCHEME};package=${ANDROID_PACKAGE};S.browser_fallback_url=${encodeURIComponent(stores.android)};end`;
  }
  return `${APP_SCHEME}://${rest}`;
}

function StoreButton({ href, store }: { href: string; store: "ios" | "android" }) {
  return (
    <a
      href={href}
      className="inline-flex min-w-[150px] flex-1 flex-col items-start rounded-xl bg-black px-4 py-2 text-white transition hover:bg-neutral-800"
    >
      <span className="text-[10px] leading-tight opacity-80">{store === "ios" ? "Download on the" : "Get it on"}</span>
      <span className="text-base font-semibold leading-tight">{store === "ios" ? "App Store" : "Google Play"}</span>
    </a>
  );
}

export function OpenApp({ target, stores }: { target: string; stores: StoreLinks }) {
  const [platform, setPlatform] = useState<Platform | null>(null);
  const [triedApp, setTriedApp] = useState(false);

  useEffect(() => {
    const p = detectPlatform();
    setPlatform(p);
    if (p === "other") return;
    // Try the app straight away. If we're still here (and visible) shortly
    // after, it isn't installed: go to the store (iOS; Android's intent URL
    // already falls back on its own).
    let cancelled = false;
    const cancel = () => {
      if (document.visibilityState === "hidden") cancelled = true;
    };
    document.addEventListener("visibilitychange", cancel);
    window.addEventListener("pagehide", () => (cancelled = true), { once: true });
    window.location.href = appHref(p, target, stores);
    setTriedApp(true);
    const timer = window.setTimeout(() => {
      if (!cancelled && p === "ios") window.location.href = stores.ios;
    }, 2200);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", cancel);
    };
  }, [target, stores]);

  const isPhone = platform === "ios" || platform === "android";

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#f4f2ec] px-4 py-10">
      <div className="w-full max-w-sm rounded-2xl border border-[#e7e2d6] border-t-4 border-t-[#14532d] bg-white p-7 text-center shadow-sm">
        <Image src="/logo.png" alt="TYB Golf" width={56} height={56} className="mx-auto h-14 w-14 object-contain" priority />
        <h1 className="mt-4 text-xl font-bold text-[#1c1917]">
          {isPhone ? "Opening TYB Golf…" : "TYB Golf is on your phone"}
        </h1>
        <p className="mt-2 text-sm leading-6 text-[#6b6458]">
          {isPhone
            ? "If the app doesn't open, tap the button below or download it."
            : "Open this link on your phone, or download TYB Golf below."}
        </p>
        {isPhone ? (
          <a
            href={platform ? appHref(platform, target, stores) : "#"}
            className="mt-5 inline-flex w-full items-center justify-center rounded-lg bg-[#14532d] px-5 py-3 text-sm font-semibold text-white"
          >
            {triedApp ? "Open TYB Golf" : "Open the app"}
          </a>
        ) : null}
        <div className="mt-5 flex flex-wrap gap-3">
          {platform !== "android" ? <StoreButton href={stores.ios} store="ios" /> : null}
          {platform !== "ios" ? <StoreButton href={stores.android} store="android" /> : null}
        </div>
      </div>
    </main>
  );
}
