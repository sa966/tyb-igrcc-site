import type { Metadata } from "next";

import { LegalShell } from "@/components/legal/legal-shell";

import { DeleteRequestForm } from "./DeleteRequestForm";

export const metadata: Metadata = {
  title: "Delete Your Account | TYB IGRCC",
  description: "How to delete your TYB Golf account and what happens to your data",
};

export default function DeleteAccountPage() {
  return (
    <LegalShell title="Delete your account" current="/delete-account">
      <div className="space-y-8 text-[15px] leading-relaxed text-foreground/90">
        <section className="space-y-3">
          <h2 className="text-xl font-semibold text-foreground">In the TYB Golf app</h2>
          <ol className="list-decimal space-y-1.5 pl-6">
            <li>Open the app and sign in.</li>
            <li>Go to <strong className="font-semibold text-foreground">Profile → Notifications &amp; settings</strong>.</li>
            <li>Tap <strong className="font-semibold text-foreground">Delete my account</strong> at the bottom, read what happens, and continue.</li>
            <li>Confirm with the code we email you (or your password if you have no verified email).</li>
          </ol>
          <p>Your account is switched off straight away and you&apos;re signed out on every device.</p>
        </section>

        <section className="space-y-3">
          <h2 className="text-xl font-semibold text-foreground">What happens to your data</h2>
          <ul className="list-disc space-y-1.5 pl-6">
            <li>Your account is deactivated immediately and can no longer be used to sign in.</li>
            <li>
              After <strong className="font-semibold text-foreground">30 days</strong> your personal details — name, email,
              phone number, username, photo, date of birth and address — are permanently anonymised, and your
              connections, notifications and saved devices are removed.
            </li>
            <li>
              Payment, booking, wallet and score records are kept for the club&apos;s accounts and competition results,
              but they no longer show who you are.
            </li>
            <li>During the 30 days, the club office can restore your account if you change your mind.</li>
          </ul>
        </section>

        <section className="space-y-4 border-t border-border pt-8">
          <div className="space-y-2">
            <h2 className="text-xl font-semibold text-foreground">Can&apos;t use the app? Ask us here</h2>
            <p>
              Tell us who you are and how to find your account. Club staff will verify your identity before
              anything is deleted, and contact you using the details you give.
            </p>
          </div>
          <DeleteRequestForm />
        </section>
      </div>
    </LegalShell>
  );
}
