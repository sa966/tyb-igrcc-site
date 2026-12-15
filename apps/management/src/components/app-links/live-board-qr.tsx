"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

import { GetAppBanner, detectPlatform, openHref, type Platform } from "@/components/app-links/get-app-banner";
import { boardPath, type StoreLinks } from "@/lib/app-links";

/**
 * Scoreboard footer: a QR code that opens THIS tournament's leaderboard in the
 * TYB Golf app. Scanned on a phone, the board page opens and hands straight
 * over to the app (or the store when it isn't installed). The code follows the
 * tournament the screen is showing.
 */
export function LiveBoardQr({ stores, tournamentId }: { stores: StoreLinks; tournamentId: string }) {
  const [platform, setPlatform] = useState<Platform>("other");
  const [qr, setQr] = useState("");
  useEffect(() => setPlatform(detectPlatform()), []);

  // Phone arriving from the QR (?open=app): jump into the app once.
  useEffect(() => {
    if (platform === "other") return;
    const url = new URL(window.location.href);
    if (url.searchParams.get("open") !== "app") return;
    window.location.href = openHref(platform, boardPath(tournamentId), stores);
  }, [platform, tournamentId, stores]);

  useEffect(() => {
    if (platform !== "other") return;
    let cancelled = false;
    const target = `${window.location.origin}${boardPath(tournamentId)}${tournamentId ? "&" : "?"}open=app`;
    void import("qrcode").then(({ toDataURL }) =>
      toDataURL(target, { margin: 1, width: 256, errorCorrectionLevel: "M" }).then((data) => {
        if (!cancelled) setQr(data);
      }),
    );
    return () => {
      cancelled = true;
    };
  }, [platform, tournamentId]);

  if (platform !== "other") {
    return (
      <GetAppBanner
        compact
        path={boardPath(tournamentId)}
        stores={stores}
        title="Follow the leaderboard live in the TYB Golf app"
      />
    );
  }
  return (
    <section className="flex items-center justify-between gap-4" aria-label="Follow the leaderboard in the TYB Golf app">
      <div className="flex min-w-0 items-center gap-3">
        <Image src="/logo.png" alt="" width={28} height={28} className="shrink-0 rounded-md bg-white" />
        <div className="min-w-0">
          <p className="text-sm font-medium leading-snug">Follow the leaderboard live in the TYB Golf app</p>
          <p className="text-xs opacity-70">
            Scan to open it in the app ·{" "}
            <a href={stores.ios} target="_blank" rel="noopener noreferrer" className="underline">App Store</a>
            {" · "}
            <a href={stores.android} target="_blank" rel="noopener noreferrer" className="underline">Google Play</a>
          </p>
        </div>
      </div>
      {qr ? (
        // eslint-disable-next-line @next/next/no-img-element -- generated data URI
        <img src={qr} alt="QR code: open this leaderboard in the TYB Golf app" className="size-20 shrink-0 rounded-md bg-white p-1" />
      ) : (
        <div className="size-20 shrink-0 rounded-md bg-white/60" aria-hidden />
      )}
    </section>
  );
}
