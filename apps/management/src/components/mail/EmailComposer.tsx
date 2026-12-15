"use client";

import { Plus, Trash2 } from "lucide-react";

import { MAIL_LIMITS, type MailDraft } from "@/api/schemas/mail.schema";
import { Button } from "@/components/ui/button";
import { FormField, TextareaField } from "@/components/ui/form-fields";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

/** The form half of the composer: every part of the structured email. */
export function EmailComposer({
  draft,
  onChange,
  disabled,
}: {
  draft: MailDraft;
  onChange: (next: MailDraft) => void;
  disabled?: boolean;
}) {
  const set = <K extends keyof MailDraft>(key: K, value: MailDraft[K]) => onChange({ ...draft, [key]: value });
  const setSection = (index: number, patch: Partial<MailDraft["sections"][number]>) =>
    set(
      "sections",
      draft.sections.map((s, i) => (i === index ? { ...s, ...patch } : s)),
    );

  return (
    <div className="flex flex-col gap-4">
      <FormField
        label="Subject"
        value={draft.subject}
        onChange={(event) => set("subject", event.target.value.slice(0, MAIL_LIMITS.subject))}
        placeholder="e.g. Membership renewal opens on 1 January"
        required
        disabled={disabled}
      />
      <FormField
        label="Heading (optional)"
        value={draft.heading}
        onChange={(event) => set("heading", event.target.value.slice(0, MAIL_LIMITS.heading))}
        placeholder="Shown at the top of the email; defaults to the subject"
        disabled={disabled}
      />
      <div className="flex items-center gap-2">
        <Checkbox
          id="mail-greeting"
          checked={draft.greeting}
          onCheckedChange={(on) => set("greeting", on === true)}
          disabled={disabled}
        />
        <Label htmlFor="mail-greeting" className="text-sm font-normal text-foreground">
          Greet each person by first name (“Hi Alex,”)
        </Label>
      </div>

      <div className="flex flex-col gap-3">
        {draft.sections.map((section, index) => (
          <div key={index} className="flex flex-col gap-2 rounded-lg border border-border p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-foreground">Section {index + 1}</span>
              {draft.sections.length > 1 ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove section ${index + 1}`}
                  onClick={() => set("sections", draft.sections.filter((_, i) => i !== index))}
                  disabled={disabled}
                >
                  <Trash2 className="size-4" aria-hidden />
                </Button>
              ) : null}
            </div>
            <FormField
              label="Title (optional)"
              value={section.title}
              onChange={(event) => setSection(index, { title: event.target.value.slice(0, MAIL_LIMITS.sectionTitle) })}
              disabled={disabled}
            />
            <TextareaField
              label="Text"
              value={section.body}
              onChange={(event) => setSection(index, { body: event.target.value.slice(0, MAIL_LIMITS.sectionBody) })}
              rows={4}
              helperText={`${section.body.length}/${MAIL_LIMITS.sectionBody}`}
              required
              disabled={disabled}
            />
          </div>
        ))}
        {draft.sections.length < MAIL_LIMITS.sections ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="self-start"
            onClick={() => set("sections", [...draft.sections, { title: "", body: "" }])}
            disabled={disabled}
          >
            <Plus className="size-4" aria-hidden /> Add section
          </Button>
        ) : null}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <FormField
          label="Button text (optional)"
          value={draft.buttonLabel}
          onChange={(event) => set("buttonLabel", event.target.value.slice(0, MAIL_LIMITS.buttonLabel))}
          placeholder="e.g. Renew now"
          disabled={disabled}
        />
        <FormField
          label="Button link"
          value={draft.buttonUrl}
          onChange={(event) => set("buttonUrl", event.target.value)}
          placeholder="https://"
          disabled={disabled}
        />
      </div>
      <FormField
        label="Small print (optional)"
        value={draft.note}
        onChange={(event) => set("note", event.target.value.slice(0, MAIL_LIMITS.note))}
        placeholder="e.g. You are receiving this because you are a member."
        disabled={disabled}
      />
    </div>
  );
}
