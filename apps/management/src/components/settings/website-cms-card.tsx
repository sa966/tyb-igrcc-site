"use client";

import { useState } from "react";
import { ExternalLink } from "lucide-react";
import { toast } from "sonner";

import { ConfirmShell } from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { PasswordReveal } from "@/components/ui/password-reveal";
import { useResetWebsiteCmsPassword, useWebsiteCmsStatus } from "@/hooks/api/use-website-cms";
import { getErrorMessage } from "@/lib/errors";

const CMS_URL = (process.env.NEXT_PUBLIC_CMS_URL || "").trim();

const when = (value: string | null) =>
  value ? new Date(value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : null;

/**
 * The website CMS has no password of its own: this is where it is set. Resetting shows the new
 * password once (copy it then); only a hash is kept, so it can never be read back, only reset.
 */
export function WebsiteCmsCard() {
  const status = useWebsiteCmsStatus();
  const reset = useResetWebsiteCmsPassword();
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState<string | null>(null);

  const submit = () =>
    reset.mutate(undefined, {
      onSuccess: (data) => {
        setConfirming(false);
        setPassword(data.password);
      },
      onError: (error) => toast.error(getErrorMessage(error, "Couldn't reset the CMS password")),
    });

  const data = status.data;
  return (
    <section className="overflow-hidden rounded-lg border border-border bg-card">
      <h2 className="border-b border-border px-4 py-3 text-sm font-semibold text-foreground">Website CMS</h2>
      <div className="flex flex-col gap-4 p-4">
        <p className="text-sm text-muted-foreground">
          The CMS where the club edits the website. Its sign-in password is set here and nowhere else. Resetting makes a
          new one, shows it once so you can copy it, and the old one stops working.
        </p>
        {status.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : status.isError ? (
          <p className="text-sm text-destructive">{getErrorMessage(status.error, "Couldn't load the CMS status")}</p>
        ) : (
          <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[10rem_1fr]">
            <dt className="text-muted-foreground">Password</dt>
            <dd className="text-foreground">{data?.configured ? "Set" : "Not set yet. Nobody can sign in until you reset it."}</dd>
            {data?.configured && data.updatedAt ? (
              <>
                <dt className="text-muted-foreground">Last reset</dt>
                <dd className="text-foreground">
                  {when(data.updatedAt)}
                  {data.updatedByName ? ` by ${data.updatedByName}` : ""}
                </dd>
              </>
            ) : null}
            {CMS_URL ? (
              <>
                <dt className="text-muted-foreground">Sign in at</dt>
                <dd>
                  <a href={`${CMS_URL.replace(/\/$/, "")}/cms`} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-foreground underline underline-offset-2">
                    {CMS_URL.replace(/^https?:\/\//, "").replace(/\/$/, "")}/cms <ExternalLink className="size-3.5" aria-hidden />
                  </a>
                </dd>
              </>
            ) : null}
          </dl>
        )}
        <div>
          <Button variant="outline" size="sm" onClick={() => setConfirming(true)} disabled={status.isLoading || status.isError}>
            {data?.configured ? "Reset password" : "Set password"}
          </Button>
        </div>
      </div>

      <ConfirmShell
        open={confirming}
        onOpenChange={setConfirming}
        title={data?.configured ? "Reset the CMS password?" : "Set the CMS password?"}
        description="A new random password is made. Anyone signed in to the CMS stays signed in until their session ends; the old password stops working now."
        confirmLabel={data?.configured ? "Reset password" : "Set password"}
        tone="danger"
        busy={reset.isPending}
        onConfirm={submit}
      />

      <ConfirmShell
        open={password !== null}
        onOpenChange={(next) => !next && setPassword(null)}
        title="CMS password"
        description="Copy it now and keep it somewhere safe."
        confirmLabel="Done"
        showCancel={false}
        onConfirm={() => setPassword(null)}
      >
        {password ? <PasswordReveal password={password} note="This is the only time the password is shown. If you lose it, reset it again here." /> : null}
      </ConfirmShell>
    </section>
  );
}
