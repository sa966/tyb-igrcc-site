import { Suspense, type ReactElement } from "react";
import type { Metadata } from "next";

import { boardPath, getStoreLinks, smartAppBanner } from "@/lib/app-links";

import { ScoreboardClient } from "./scoreboard-client";

type ScoreboardPageProps = {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
};

function getSearchParam(
  value: string | string[] | undefined,
): string | undefined {
  if (!value) return undefined;
  return Array.isArray(value) ? value[0] : value;
}

export async function generateMetadata(props: ScoreboardPageProps): Promise<Metadata> {
  const searchParams = await props.searchParams;
  const tournamentId = getSearchParam(searchParams?.tournamentId)?.trim() || "";
  const title = "Live scoreboard | TYB IGRCC";
  const description = "Live tournament scores from TYB International Golf & Country Club.";
  return {
    title,
    description,
    openGraph: { title, description, images: [{ url: "/og-image.png", width: 1200, height: 630, alt: title }] },
    twitter: { card: "summary_large_image", title, description, images: ["/og-image.png"] },
    other: smartAppBanner(boardPath(tournamentId)),
  };
}

export default async function ScoreboardPage(props: ScoreboardPageProps): Promise<ReactElement> {
  const searchParams = await props.searchParams;
  const tournamentId = getSearchParam(searchParams?.tournamentId)?.trim() || "";
  const fullscreen = getSearchParam(searchParams?.fullscreen) === "1";
  // Shown on every view, display screens included: people scan it from the clubhouse TV.
  const stores = await getStoreLinks();

  return (
    <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">Loading scoreboard…</div>}>
      <ScoreboardClient
        key={`${tournamentId}:${fullscreen ? "1" : "0"}`}
        initialTournamentId={tournamentId}
        initialFullscreen={fullscreen}
        stores={stores}
      />
    </Suspense>
  );
}
