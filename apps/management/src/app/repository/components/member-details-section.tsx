"use client";

import { useState } from "react";
import { PencilLine, UserPlus } from "lucide-react";

import type { LinkedMember, MemberChangeKind, PublicMemberDetail } from "@/api/schemas/membership.schema";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { formatDate, formatName, numberOrDash } from "../utils";
import { AddMemberDialog, EditDetailsDialog, PlanDialog } from "./member-request-dialogs";

type MemberDetailsSectionProps = {
  memberDetail?: PublicMemberDetail;
  isLoading: boolean;
  isError?: boolean;
  onOpenMember: (publicId: string) => void;
};

/** Matches MAX_PENDING_PER_MEMBER in the API's change_requests.py. */
const MAX_PENDING_REQUESTS = 5;

const DUES_DOT: Record<string, string> = {
  paid: "bg-primary",
  active: "bg-primary",
  new: "bg-sky-500",
};

const personName = (p: Pick<LinkedMember, "title" | "firstName" | "middleName" | "lastName">) =>
  formatName(p.title ? `${p.title}.` : "", p.firstName, p.middleName, p.lastName);

/**
 * Public member card. A member's own details save straight away; new family
 * members / colleagues wait for the club to verify them. Contact details and
 * date of birth are never shown.
 */
export function MemberDetailsSection({ memberDetail, isLoading, isError, onOpenMember }: MemberDetailsSectionProps) {
  const [dialog, setDialog] = useState<MemberChangeKind | null>(null);
  const [brokenPhoto, setBrokenPhoto] = useState<string | null>(null);

  if (isLoading) {
    return <div className="h-72 animate-pulse rounded-xl border border-border bg-card" />;
  }
  if (!memberDetail) {
    return (
      <p className="rounded-xl border border-border bg-card px-4 py-12 text-center text-sm text-muted-foreground">
        {isError ? "Member not found." : "No details for this member."}
      </p>
    );
  }

  if (memberDetail.repository?.profileSubmitted) {
    return (
      <section className="rounded-xl border border-border bg-card px-6 py-10 text-center">
        <p className="text-base font-medium text-foreground">Thank you, your profile has been updated.</p>
        <p className="mt-2 text-sm text-muted-foreground">
          Have any issues? Contact the club desk at{" "}
          <a href="mailto:support@tybigrcc.ng" className="font-medium text-foreground underline-offset-4 hover:underline">
            support@tybigrcc.ng
          </a>
          .
        </p>
      </section>
    );
  }

  const { account, publicId } = memberDetail;
  const info = memberDetail.repository;
  const primary = memberDetail.memberships?.[0];
  const name = personName(account);
  const handicap = numberOrDash(account.handicap);
  const years = Object.entries(memberDetail.membershipStatus ?? {}).sort(([a], [b]) => b.localeCompare(a));
  const planType = info?.planType === "corporate" ? "corporate" : "family";
  const linked = info?.linkedMembers ?? [];
  const pendingPeople = info?.pendingRequests?.addMember ?? 0;
  const pendingPlan = (info?.pendingRequests?.plan ?? 0) > 0;
  // The cap counts every kind of waiting request, not just additions.
  const pendingTotal = Object.values(info?.pendingRequests ?? {}).reduce((sum, n) => sum + (n ?? 0), 0);
  const roomForPeople = Math.max(0, MAX_PENDING_REQUESTS - pendingTotal);
  const canCorrectPlan = !info?.mainMember && Boolean(primary);
  const facts: Array<[string, string]> = [
    ["Handicap", handicap],
    ["Plan", primary?.plan?.planName ?? "—"],
    ["Member since", formatDate(account.joinedDate, "MMMM yyyy")],
    ["Renewal", formatDate(primary?.renewalDate)],
  ];

  return (
    <section className="overflow-hidden rounded-xl border border-border bg-card">
      <header className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between md:p-6">
        <div className="flex min-w-0 items-center gap-4">
          <div className="relative size-16 shrink-0 overflow-hidden rounded-full bg-muted ring-1 ring-border">
            {account.profileImageUrl && brokenPhoto !== account.profileImageUrl ? (
              // eslint-disable-next-line @next/next/no-img-element -- member photos live on several storage hosts
              <img
                src={account.profileImageUrl}
                alt={name}
                className="size-full object-cover"
                onError={() => setBrokenPhoto(account.profileImageUrl ?? null)}
              />
            ) : (
              <span className="flex size-full items-center justify-center text-lg font-medium text-muted-foreground">
                {(account.firstName?.[0] ?? "") + (account.lastName?.[0] ?? "")}
              </span>
            )}
          </div>
          <div className="min-w-0">
            <h2 className="truncate text-lg font-semibold tracking-tight text-foreground">{name}</h2>
            <p className="mt-0.5 flex items-center gap-1.5 text-sm text-muted-foreground">
              {memberDetail.displayStatus === "Active" ? <span className="size-1.5 rounded-full bg-primary" aria-hidden /> : null}
              <span className="capitalize">
                {[memberDetail.displayStatus, primary?.plan?.membershipType].filter(Boolean).join(" · ") || "Member"}
              </span>
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 sm:justify-end">
          <Button variant="outline" size="sm" onClick={() => setDialog("profile")}>
            <PencilLine />
            Edit details
          </Button>
          {info?.canAddMembers ? (
            <Button variant="outline" size="sm" onClick={() => setDialog("add_member")} disabled={roomForPeople === 0}>
              <UserPlus />
              {planType === "corporate" ? "Add colleagues" : "Add family members"}
            </Button>
          ) : null}
        </div>
      </header>

      {pendingPeople || pendingPlan ? (
        <div className="flex flex-col gap-1 border-t border-border bg-muted/50 px-5 py-2.5 text-sm text-muted-foreground md:px-6">
          {pendingPlan ? <p>A plan correction is waiting for the club&apos;s review.</p> : null}
          {pendingPeople ? (
            <p>
              {pendingPeople === 1
                ? "One person is waiting for the club to verify them before joining this membership."
                : `${pendingPeople} people are waiting for the club to verify them before joining this membership.`}
            </p>
          ) : null}
        </div>
      ) : null}

      <dl className="grid grid-cols-2 border-t border-border sm:grid-cols-4">
        {facts.map(([label, value], index) => (
          <div
            key={label}
            className={cn(
              "px-5 py-4 md:px-6",
              index % 2 === 1 && "border-l border-border",
              index >= 2 && "border-t border-border sm:border-t-0",
              index === 2 && "sm:border-l",
            )}
          >
            <dt className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
              {label}
              {label === "Plan" && canCorrectPlan ? (
                <button
                  type="button"
                  onClick={() => setDialog("plan")}
                  className="text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
                >
                  Wrong plan?
                </button>
              ) : null}
            </dt>
            <dd className="mt-1 truncate text-sm font-medium tabular-nums text-foreground">{value}</dd>
          </div>
        ))}
      </dl>

      {info?.mainMember ? (
        <div className="border-t border-border px-5 py-4 text-sm md:px-6">
          <span className="text-muted-foreground">On the membership of </span>
          <button
            type="button"
            onClick={() => onOpenMember(info.mainMember!.publicId)}
            className="font-medium text-foreground underline-offset-4 hover:underline"
          >
            {personName(info.mainMember)}
          </button>
        </div>
      ) : null}

      {linked.length ? (
        <div className="border-t border-border px-5 py-4 md:px-6">
          <h3 className="text-xs text-muted-foreground">Also on this membership</h3>
          <ul className="mt-2 divide-y divide-border">
            {linked.map((person) => (
              <li key={person.publicId}>
                <button
                  type="button"
                  onClick={() => onOpenMember(person.publicId)}
                  className="flex w-full items-center justify-between gap-3 py-2 text-left text-sm hover:text-foreground"
                >
                  <span className="truncate font-medium text-foreground">{personName(person)}</span>
                  {person.memberRelationship ? (
                    <span className="shrink-0 text-muted-foreground">{person.memberRelationship}</span>
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {years.length ? (
        <div className="border-t border-border px-5 py-4 md:px-6">
          <h3 className="text-xs text-muted-foreground">Subscriptions</h3>
          <ul className="mt-2.5 flex flex-wrap gap-x-5 gap-y-2">
            {years.map(([year, status]) => (
              <li key={year} className="inline-flex items-center gap-2 text-sm tabular-nums">
                <span
                  className={cn("size-1.5 rounded-full", DUES_DOT[status?.toLowerCase() ?? ""] ?? "bg-amber-500")}
                  aria-hidden
                />
                <span className="font-medium text-foreground">{year}</span>
                <span className="capitalize text-muted-foreground">{status ?? "—"}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <EditDetailsDialog
        open={dialog === "profile"}
        onOpenChange={(open) => setDialog(open ? "profile" : null)}
        publicId={publicId}
        currentPhotoUrl={account.profileImageUrl}
        current={{
          title: account.title ?? "",
          firstName: account.firstName ?? "",
          middleName: account.middleName ?? "",
          lastName: account.lastName ?? "",
          gender: account.gender === "male" || account.gender === "female" ? account.gender : "",
          handicap: handicap === "—" ? "" : handicap,
          joinedDate: account.joinedDate?.slice(0, 10) ?? "",
          dateOfBirth: "",
        }}
      />
      {canCorrectPlan ? (
        <PlanDialog
          open={dialog === "plan"}
          onOpenChange={(open) => setDialog(open ? "plan" : null)}
          publicId={publicId}
          currentPlanName={primary?.plan?.planName}
        />
      ) : null}
      {info?.canAddMembers ? (
        <AddMemberDialog
          open={dialog === "add_member"}
          onOpenChange={(open) => setDialog(open ? "add_member" : null)}
          publicId={publicId}
          planType={planType}
          maxPeople={roomForPeople}
        />
      ) : null}
    </section>
  );
}
