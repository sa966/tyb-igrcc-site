"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

import { ANDROID_PACKAGE, APP_SCHEME, type StoreLinks } from "@/lib/app-links";

export type Platform = "ios" | "android" | "other";

export function detectPlatform(): Platform {
  const ua = navigator.userAgent;
  if (/android/i.test(ua)) return "android";
  // iPadOS reports a Mac UA; touch support gives it away.
  if (/iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) return "ios";
  return "other";
}

/** Deep link into the installed app for this page's path. On Android an
 *  intent:// URL falls back to the Play Store when the app is missing. */
export function openHref(platform: Platform, path: string, stores: StoreLinks): string {
  const rest = path.replace(/^\/+/, "");
  if (platform === "android") {
    return `intent://${rest}#Intent;scheme=${APP_SCHEME};package=${ANDROID_PACKAGE};S.browser_fallback_url=${encodeURIComponent(stores.android)};end`;
  }
  return `${APP_SCHEME}://${rest}`;
}

function StoreButton({ href, store }: { href: string; store: "ios" | "android" }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex min-w-[150px] flex-1 flex-col items-start rounded-xl bg-black px-4 py-2 text-white transition hover:bg-neutral-800"
    >
      <span className="text-[10px] leading-tight opacity-80">{store === "ios" ? "Download on the" : "Get it on"}</span>
      <span className="text-base font-semibold leading-tight">{store === "ios" ? "App Store" : "Google Play"}</span>
    </a>
  );
}

/**
 * "Get the app" call to action for public share pages: on a phone, open this
 * content in TYB Golf (or install it from the right store); on a desktop,
 * both store links.
 */
export function GetAppBanner({
  path,
  stores,
  title = "Get the TYB Golf app",
  subtitle = "Book tee times, score your rounds and follow the club’s live leaderboards.",
  compact = false,
  qr,
}: {
  path: string;
  stores: StoreLinks;
  title?: string;
  subtitle?: string;
  compact?: boolean;
  /** QR images for the store links (see storeQrCodes); shown in the compact strip on desktop. */
  qr?: StoreLinks;
}) {
  const [platform, setPlatform] = useState<Platform>("other");
  useEffect(() => setPlatform(detectPlatform()), []);

  const mobile = platform !== "other";
  if (compact) {
    // Desktop/TV: a QR per store to scan with a phone. On a phone: open the app directly.
    return (
      <section
        className="flex items-center justify-between gap-4"
        aria-label="Get the TYB Golf app"
      >
        <div className="flex min-w-0 items-center gap-3">
          <Image src="/logo.png" alt="" width={28} height={28} className="shrink-0 rounded-md bg-white" />
          <p className="text-sm font-medium leading-snug">{title}</p>
        </div>
        {mobile ? (
          <a
            href={openHref(platform, path, stores)}
            className="inline-flex h-8 shrink-0 items-center rounded-md bg-neutral-900 px-3 text-xs font-medium text-white hover:bg-neutral-700 dark:bg-white dark:text-neutral-900 dark:hover:bg-neutral-200"
          >
            Open in app
          </a>
        ) : qr ? (
          <div className="flex shrink-0 gap-3">
            {(["ios", "android"] as const).map((store) => (
              <a
                key={store}
                href={stores[store]}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-2 text-[11px] opacity-80 hover:opacity-100"
              >
                {/* eslint-disable-next-line @next/next/no-img-element -- generated SVG data URI */}
                <img src={qr[store]} alt={`QR code for ${store === "ios" ? "the App Store" : "Google Play"}`} className="size-16 rounded-md bg-white p-1" />
                {store === "ios" ? "App Store" : "Google Play"}
              </a>
            ))}
          </div>
        ) : null}
      </section>
    );
  }
  return (
    <section
      className="w-full rounded-2xl bg-[#123524] px-6 py-5 text-white shadow-lg"
      aria-label="Get the TYB Golf app"
    >
      <div className="flex flex-col gap-4">
        <div className="flex min-w-0 flex-1 items-center gap-3">
          <Image src="/logo.png" alt="" width={44} height={44} className="shrink-0 rounded-xl bg-white p-1" />
          <div className="min-w-0">
            <p className="text-base font-bold leading-tight">{title}</p>
            <p className="mt-0.5 text-sm text-white/75">{subtitle}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {mobile ? (
            <a
              href={openHref(platform, path, stores)}
              className="inline-flex flex-1 items-center justify-center rounded-xl bg-[#E0B355] px-4 py-2.5 text-sm font-bold text-[#123524] transition hover:bg-[#ebc271]"
            >
              Open in TYB Golf
            </a>
          ) : null}
          {platform !== "android" ? <StoreButton href={stores.ios} store="ios" /> : null}
          {platform !== "ios" ? <StoreButton href={stores.android} store="android" /> : null}
        </div>
      </div>
    </section>
  );
}
