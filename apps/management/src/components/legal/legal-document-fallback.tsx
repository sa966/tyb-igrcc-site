"use client";

import type { LegalSlug } from "@/api/agents/legal";
import { usePublicLegalDocument } from "@/hooks/api/use-legal";

import { LegalText } from "./legal-text";

/** Used when the server couldn't reach the API: load the page in the browser. */
export function LegalDocumentFallback({ slug }: { slug: LegalSlug }) {
  const query = usePublicLegalDocument(slug);
  if (query.isLoading) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (query.isError || !query.data?.body) {
    return (
      <p className="text-sm text-muted-foreground">
        This page couldn&apos;t be loaded right now. Please try again in a moment.
      </p>
    );
  }
  return <LegalText body={query.data.body} />;
}
