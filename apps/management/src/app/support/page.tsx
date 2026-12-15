import type { Metadata } from "next";
import { SupportClient } from "./SupportClient";

export const metadata: Metadata = {
  title: "Support | TYB IGRCC",
  description: "Support and contact information for TYB International Golf & Country Club",
};

export default function SupportPage() {
  return (
    <SupportClient>
      <div className="space-y-12">
        <section id="overview" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Overview</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <p>
              TYB International Golf & Country Club support assists members and app users with account access, bookings,
              tournament registration, payments, membership questions, and general service issues.
            </p>
            <p>
              If your issue relates to privacy, terms, or deleting your account, the dedicated pages linked below may
              answer it faster. For anything unresolved, contact our support team directly.
            </p>
          </div>
        </section>

        <section id="contact-channels" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Contact Channels</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <div className="rounded-xl bg-muted p-6">
              <p>
                <strong className="text-foreground">Email:</strong> support@tybigcc.com
              </p>
              <p>
                <strong className="text-foreground">Phone:</strong> +234 (0) 904 141 1112
              </p>
              <p>
                <strong className="text-foreground">Address:</strong> Brig Gen KH Yakubu Street, Shehu Musa Yar&apos;dua
                Barracks, Asokoro, Abuja., Nigeria
              </p>
            </div>
            <ul className="list-disc space-y-2 pl-6">
              <li>Use email for detailed issues, screenshots, billing questions, and follow-up requests.</li>
              <li>Use phone support for urgent account access or time-sensitive booking issues.</li>
              <li>Include your full name, registered email, and membership ID if available.</li>
            </ul>
          </div>
        </section>

        <section id="hours" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Support Hours</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <p>
              Our support team monitors requests during regular club operating hours and processes email inquiries in
              the order they are received.
            </p>
            <div className="rounded-xl border border-border bg-muted p-6">
              <p>
                <strong className="text-foreground">Weekdays:</strong> 9:00 AM to 5:00 PM
              </p>
              <p>
                <strong className="text-foreground">Weekends and Public Holidays:</strong> Limited support availability
              </p>
            </div>
            <p>Requests submitted outside support hours are handled on the next available business day.</p>
          </div>
        </section>

        <section id="help-topics" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Common Requests</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <div>
              <h3 className="mb-2 text-lg font-semibold text-foreground">Account and Login</h3>
              <ul className="list-disc space-y-2 pl-6">
                <li>Password reset and sign-in problems</li>
                <li>Profile updates and membership account verification</li>
                <li>Account recovery after device changes</li>
              </ul>
            </div>
            <div>
              <h3 className="mb-2 text-lg font-semibold text-foreground">Bookings and Tournaments</h3>
              <ul className="list-disc space-y-2 pl-6">
                <li>Tee time booking errors or schedule conflicts</li>
                <li>Tournament registration and event participation questions</li>
                <li>Cancellation or amendment requests</li>
              </ul>
            </div>
            <div>
              <h3 className="mb-2 text-lg font-semibold text-foreground">Payments and Billing</h3>
              <ul className="list-disc space-y-2 pl-6">
                <li>Payment confirmation issues and failed transactions</li>
                <li>Receipt requests and invoice questions</li>
                <li>Membership fee and billing clarification</li>
              </ul>
            </div>
          </div>
        </section>

        <section id="before-contacting" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Before You Contact Us</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <p>Including the right details reduces back-and-forth and speeds up resolution.</p>
            <ul className="list-disc space-y-2 pl-6">
              <li>State the issue clearly and describe what you were trying to do.</li>
              <li>Share the date, time, and screen where the problem occurred.</li>
              <li>Attach screenshots if the issue appears in the app or on the web portal.</li>
              <li>Mention your device type and operating system for technical issues.</li>
              <li>Do not send full card numbers, passwords, or other sensitive credentials.</li>
            </ul>
          </div>
        </section>

        <section id="response-times" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Response Times</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <p>Typical support response targets are:</p>
            <div className="rounded-xl bg-muted p-6">
              <ul className="list-disc space-y-2 pl-6">
                <li>Urgent access or booking issues: within 1 business day</li>
                <li>General support requests: within 2 business days</li>
                <li>Billing or account review cases: within 3 business days</li>
              </ul>
            </div>
            <p>
              Complex cases may take longer where verification, transaction review, or coordination with club
              operations is required.
            </p>
          </div>
        </section>

        <section id="escalation" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Escalation</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <p>
              If your issue remains unresolved after initial contact, reply to the same email thread or reference your
              earlier case details when calling support. This helps us trace the issue history and avoid duplicate work.
            </p>
            <div className="rounded-xl border border-amber-400/40 bg-amber-50 p-4">
              <p className="text-sm font-medium text-amber-700">
                For data privacy concerns or account deletion matters, mention that explicitly so the request can be
                routed to the appropriate team.
              </p>
            </div>
          </div>
        </section>

        <section id="contact" className="scroll-mt-24 rounded-lg border border-border bg-card p-8">
          <h2 className="mb-4 text-2xl font-semibold text-foreground">Contact Us</h2>
          <div className="prose prose-sm max-w-none space-y-4 text-foreground">
            <p>If you need help with the TYB International Golf & Country Club app or services, contact us here:</p>
            <div className="rounded-xl bg-muted p-6 space-y-3">
              <p>
                <strong className="text-foreground">TYB International Golf & Country Club</strong>
              </p>
              <p>
                <strong>Email:</strong> support@tybigcc.com
              </p>
              <p>
                <strong>Phone:</strong> +234 (0) 904 141 1112
              </p>
              <p>
                <strong>Address:</strong> Brig Gen KH Yakubu Street, Shehu Musa Yar&apos;dua Barracks, Asokoro, Abuja.,
                Nigeria
              </p>
            </div>
          </div>
        </section>
      </div>
    </SupportClient>
  );
}
