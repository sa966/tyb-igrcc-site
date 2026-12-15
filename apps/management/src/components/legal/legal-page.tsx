import type { LegalDocument, LegalSlug } from "@/api/agents/legal";

import { LegalDocumentFallback } from "./legal-document-fallback";
import { LegalShell } from "./legal-shell";
import { LegalText } from "./legal-text";

const API_BASE = process.env.API_INTERNAL_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL;

async function fetchLegalDocument(slug: LegalSlug): Promise<LegalDocument | null> {
  if (!API_BASE) return null;
  try {
    const response = await fetch(`${API_BASE.replace(/\/+$/, "")}/legal/${slug}/`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) return null;
    const json = (await response.json()) as { data?: LegalDocument };
    return json.data?.body ? json.data : null;
  } catch {
    return null;
  }
}

/** A public, staff-editable legal page (privacy / terms / club rules). */
export async function LegalPage({
  slug,
  fallbackTitle,
  path,
}: {
  slug: LegalSlug;
  fallbackTitle: string;
  path: string;
}) {
  const doc = await fetchLegalDocument(slug);
  return (
    <LegalShell title={doc?.title ?? fallbackTitle} updatedAt={doc?.is_default ? null : doc?.updated_at} current={path}>
      {doc?.body ? <LegalText body={doc.body} /> : <LegalDocumentFallback slug={slug} />}
    </LegalShell>
  );
}
