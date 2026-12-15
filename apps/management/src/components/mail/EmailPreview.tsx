import type { MailDraft } from "@/api/schemas/mail.schema";

/** A close picture of the email: heading, greeting, sections, button, small print. */
export function EmailPreview({ draft, firstName = "Alex" }: { draft: MailDraft; firstName?: string }) {
  const sections = draft.sections.filter((s) => s.title.trim() || s.body.trim());
  const hasButton = draft.buttonLabel.trim() && draft.buttonUrl.trim();
  return (
    <div className="overflow-hidden rounded-lg border border-border bg-[#f6f3ec] p-3 text-[#3f3b36]" aria-label="Email preview">
      <p className="mb-2 truncate text-[11px] text-muted-foreground">
        Subject: <span className="font-medium text-foreground">{draft.subject.trim() || "—"}</span>
      </p>
      <div className="rounded-md bg-white p-5 shadow-sm">
        <p className="text-[10px] font-bold uppercase tracking-[0.14em] text-[#8a8172]">TYB Golf</p>
        <h3 className="mt-1 text-lg font-semibold leading-snug text-[#1c1917]">{draft.heading.trim() || draft.subject.trim() || "Your heading"}</h3>
        <div className="mt-4 text-[13px] leading-6">
          {draft.greeting ? <p className="mb-3">Hi {firstName},</p> : null}
          {sections.length === 0 ? <p className="text-[#8a8172]">Your message appears here.</p> : null}
          {sections.map((section, index) => (
            <div key={index} className="mb-3">
              {section.title.trim() ? <p className="mb-1 font-semibold text-[#1c1917]">{section.title.trim()}</p> : null}
              <p className="whitespace-pre-line">{section.body}</p>
            </div>
          ))}
          {hasButton ? (
            <span className="mb-3 mt-1 inline-block rounded-lg bg-[#14532d] px-4 py-2 text-[13px] font-semibold text-white">
              {draft.buttonLabel.trim()}
            </span>
          ) : null}
          {draft.note.trim() ? <p className="mt-2 text-[11px] text-[#8a8172]">{draft.note.trim()}</p> : null}
        </div>
      </div>
    </div>
  );
}
