"use client";

import { PageTitle, TabNav } from "@/components/ops/page-kit";
import { useState } from "react";
import { ExternalLink, FileText } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LegalText } from "@/components/legal/legal-text";
import { getErrorMessage } from "@/lib/errors";
import type { LegalDocument, LegalSlug } from "@/api/agents/legal";
import { useManagedLegalDocuments, useUpdateLegalDocument } from "@/hooks/api/use-legal";
import { useCanManage } from "@/hooks/use-access";

const TABS: { slug: LegalSlug; label: string }[] = [
  { slug: "privacy", label: "Privacy Policy" },
  { slug: "terms", label: "Terms of Use" },
  { slug: "club_rules", label: "Club Rules" },
];

function formatDate(value?: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

function Editor({ doc }: { doc: LegalDocument }) {
  const canManage = useCanManage();
  const [title, setTitle] = useState(doc.title);
  const [body, setBody] = useState(doc.body ?? "");
  const mutation = useUpdateLegalDocument();
  const dirty = title !== doc.title || body !== (doc.body ?? "");

  const save = async () => {
    if (!body.trim()) {
      toast.error("The page can't be empty.");
      return;
    }
    try {
      await mutation.mutateAsync({ slug: doc.slug, title: title.trim(), body });
      toast.success(`${title.trim() || "Page"} saved — it's live on the website and in the app`);
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't save the page"));
    }
  };

  return (
    <div className="flex flex-col gap-4">
      {doc.is_default ? null : <p className="text-xs text-muted-foreground">Last saved {formatDate(doc.updated_at)}</p>}
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`legal-title-${doc.slug}`} className="text-xs font-semibold text-foreground">
          Title
        </label>
        <Input id={`legal-title-${doc.slug}`} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} className="rounded-md shadow-none" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`legal-body-${doc.slug}`} className="text-xs font-semibold text-foreground">
            Text
          </label>
          <textarea
            id={`legal-body-${doc.slug}`}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            rows={28}
            spellCheck
            className="min-h-[420px] w-full rounded-md border border-primary/15 bg-card px-3 py-2 font-mono text-[13px] leading-relaxed text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          <p className="text-[11px] text-muted-foreground">
            Plain text. Start a line with <code># </code> for a heading, <code>## </code> for a sub-heading,{" "}
            <code>- </code> for a bullet or <code>1. </code> for a numbered item. Wrap words in <code>**</code> for bold.
            A blank line starts a new paragraph. Links become clickable.
          </p>
        </div>
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-foreground">Preview</span>
          <div className="min-h-[420px] overflow-auto rounded-md border border-border bg-background p-4">
            <h2 className="mb-4 text-2xl font-semibold text-foreground">{title || doc.title}</h2>
            <LegalText body={body} />
          </div>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {canManage ? (
          <Button onClick={() => void save()} disabled={!dirty || mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save page"}
          </Button>
        ) : null}
        {canManage ? (
          <Button variant="ghost" onClick={() => { setTitle(doc.title); setBody(doc.body ?? ""); }} disabled={!dirty || mutation.isPending}>
            Discard changes
          </Button>
        ) : null}
        <a
          href={doc.path}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-auto inline-flex items-center gap-1.5 text-sm font-medium text-primary underline-offset-2 hover:underline"
        >
          View public page <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        </a>
      </div>
    </div>
  );
}

/** Staff editor for the public Privacy Policy, Terms of Use and Club Rules. */
export const LegalPagesClient = () => {
  const [active, setActive] = useState<LegalSlug>("privacy");
  const query = useManagedLegalDocuments();
  const doc = query.data?.find((d) => d.slug === active);

  return (
    <div className="flex flex-col gap-6">
      <PageTitle title="Legal pages" />

      <TabNav
        label="Page"
        tabs={TABS.map((t) => ({ label: t.label, value: t.slug }))}
        value={active}
        onChange={(v) => setActive(v as LegalSlug)}
      />

      <div className="rounded-lg border border-border bg-card p-4 sm:p-6">
        {query.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : query.isError ? (
          <div className="flex flex-col items-start gap-3 text-sm">
            <p className="text-red-700">{getErrorMessage(query.error, "Couldn't load the legal pages")}</p>
            <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
              Try again
            </Button>
          </div>
        ) : doc ? (
          // Keyed by slug + save time so switching tabs or saving resets the form.
          <Editor key={`${doc.slug}:${doc.updated_at ?? "default"}`} doc={doc} />
        ) : (
          <div className="flex flex-col items-center gap-2 p-10 text-center text-sm text-muted-foreground">
            <FileText className="h-6 w-6" aria-hidden />
            Page not found.
          </div>
        )}
      </div>
    </div>
  );
};
