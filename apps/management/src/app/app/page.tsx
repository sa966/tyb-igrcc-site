import type { Metadata } from "next";

import { OpenApp } from "@/components/app-links/open-app";
import { getStoreLinks, smartAppBanner } from "@/lib/app-links";

/**
 * /app?to=/player/membership -- the link every email button uses. On a phone
 * with TYB Golf installed it opens the app on that screen (universal / app
 * link, or the tyb:// fallback below); otherwise it sends the golfer to the
 * right store. On a computer it shows both store buttons.
 */

type Props = { searchParams: Promise<{ to?: string | string[] }> };

/** Only in-app paths: "/..." with plain characters, never "//host" or a scheme. */
function safeTarget(raw: string | string[] | undefined): string {
  const value = Array.isArray(raw) ? raw[0] : raw;
  if (!value || !value.startsWith("/") || value.startsWith("//")) return "/";
  return /^\/[A-Za-z0-9/_\-?=&.%]*$/.test(value) ? value : "/";
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const target = safeTarget((await searchParams).to);
  return {
    title: "Open TYB Golf",
    robots: { index: false },
    other: smartAppBanner(target),
  };
}

export default async function OpenAppPage({ searchParams }: Props) {
  const target = safeTarget((await searchParams).to);
  const stores = await getStoreLinks();
  return <OpenApp target={target} stores={stores} />;
}
