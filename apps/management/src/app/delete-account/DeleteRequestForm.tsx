"use client";

import { useState } from "react";
import { CheckCircle2 } from "lucide-react";

import { submitPublicDeletionRequest } from "@/api/agents/account-deletion";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getErrorMessage } from "@/lib/errors";

const FIELD_CLASS = "rounded-md shadow-none";

export function DeleteRequestForm() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [tybid, setTybid] = useState("");
  const [reason, setReason] = useState("");
  const [website, setWebsite] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (!name.trim()) {
      setError("Enter your full name.");
      return;
    }
    if (!email.trim() && !phone.trim() && !tybid.trim()) {
      setError("Enter the email, phone number or Membership ID on your account so we can find it.");
      return;
    }
    setSubmitting(true);
    try {
      const message = await submitPublicDeletionRequest({
        name: name.trim(),
        email: email.trim() || undefined,
        phone: phone.trim() || undefined,
        tybid: tybid.trim() || undefined,
        reason: reason.trim() || undefined,
        website,
      });
      setDone(message);
    } catch (err) {
      setError(getErrorMessage(err, "We couldn't send your request. Please try again."));
    } finally {
      setSubmitting(false);
    }
  };

  if (done) {
    return (
      <div role="status" className="flex items-start gap-3 rounded-md border border-primary/30 bg-muted p-4">
        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden />
        <p className="text-sm text-foreground">{done}</p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <div className="space-y-1.5">
        <Label htmlFor="del-name">Full name *</Label>
        <Input id="del-name" className={FIELD_CLASS} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={200} required />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="del-email">Email on your account</Label>
          <Input id="del-email" className={FIELD_CLASS} type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" maxLength={255} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="del-phone">Phone number</Label>
          <Input id="del-phone" className={FIELD_CLASS} type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="tel" maxLength={50} />
        </div>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="del-tybid">Membership ID (if you&apos;re a member)</Label>
        <Input id="del-tybid" className={FIELD_CLASS} value={tybid} onChange={(e) => setTybid(e.target.value)} maxLength={40} placeholder="e.g. JO/001" />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="del-reason">Anything else we should know? (optional)</Label>
        <textarea
          id="del-reason"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={3}
          maxLength={2000}
          className="w-full resize-none rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
      </div>
      {/* Honeypot: hidden from people, filled in by bots. */}
      <div aria-hidden className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
        <label htmlFor="del-website">Website</label>
        <input id="del-website" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
      </div>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <Button type="submit" variant="destructive" disabled={submitting}>
        {submitting ? "Sending…" : "Request account deletion"}
      </Button>
    </form>
  );
}
