import type { Metadata } from "next";
import Image from "next/image";

import { GetAppBanner } from "@/components/app-links/get-app-banner";
import { getStoreLinks, smartAppBanner } from "@/lib/app-links";

/**
 * Landing page for a shared club news post or event. Posts are members-only,
 * so the web only points people at the app, which opens the post itself.
 */

type PageProps = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { id } = await params;
  const title = "Club news | TYB IGRCC";
  const description = "Open this post in the TYB IGRCC app.";
  const images = [{ url: "/og-image.png", width: 1200, height: 630, alt: title }];
  return {
    title,
    description,
    openGraph: { title, description, images },
    twitter: { card: "summary_large_image", title, description, images: ["/og-image.png"] },
    other: smartAppBanner(`/news/${encodeURIComponent(id)}`),
  };
}

export default async function SharedNewsPage({ params }: PageProps) {
  const { id } = await params;
  const stores = await getStoreLinks();

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-[#EFE9DC] px-4 py-12">
      <article className="w-full max-w-md rounded-3xl bg-white px-8 py-10 text-center shadow-[0_24px_60px_-20px_rgba(18,53,36,0.35)]">
        <Image src="/logo.png" alt="" width={64} height={64} className="mx-auto rounded-full" />
        <p className="mt-5 text-[11px] font-semibold uppercase tracking-[0.18em] text-neutral-500">TYB Golf · Club news</p>
        <h1 className="mt-2 text-2xl font-extrabold text-[#123524]">Someone shared a club post with you</h1>
        <p className="mt-3 text-neutral-600">News and events are in the TYB Golf app. Open it to read the post, RSVP and add events to your calendar.</p>
      </article>
      <div className="w-full max-w-md">
        <GetAppBanner path={`/news/${encodeURIComponent(id)}`} stores={stores} title="Read it in the TYB Golf app" />
      </div>
    </main>
  );
}
