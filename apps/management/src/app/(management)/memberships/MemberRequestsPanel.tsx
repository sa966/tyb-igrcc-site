"use client";

import { AccountLink } from "@/components/ops/account-link";

import { useMemo, useState, type ReactElement } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { toast } from "sonner";

import type { MemberChangeRequest } from "@/api/schemas/membership.schema";
import type { MemberChangeRequestKind, MemberChangeRequestStatus } from "@/api/agents/membership";
import { StatusDot, humanize, toneFor } from "@/components/ops/page-kit";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { AppDetailDialog, ConfirmShell } from "@/components/ui/app-dialog";
import { AppDataTable } from "@/components/ui/app-table";
import { Button } from "@/components/ui/button";
import { FilterSelect } from "@/components/ui/filter-select";
import { ComposeEmailDialog, type MailRecipient } from "@/components/mail/ComposeEmailDialog";
import { useMemberChangeRequests, useReviewMemberChangeRequest } from "@/hooks/api/use-memberships";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { getErrorMessage } from "@/lib/errors";
import { formatRelative } from "../support-requests/support-labels";
import { formatDate } from "./utils";

const STATUS_OPTIONS = [
  { label: "Pending", value: "pending" },
  { label: "Approved", value: "approved" },
  { label: "Rejected", value: "rejected" },
  { label: "All", value: "all" },
];

const KIND_OPTIONS = [
  { label: "All types", value: "all" },
  { label: "Profile update", value: "profile" },
  { label: "Add family member / colleague", value: "add_member" },
  { label: "Plan correction", value: "plan" },
  { label: "Asks to be added", value: "join" },
];

// Field order and labels; dates and gender get formatted, everything else shows as typed.
const FIELDS: Array<[key: string, label: string]> = [
  ["title", "Title"],
  ["firstName", "First name"],
  ["middleName", "Middle name"],
  ["lastName", "Surname"],
  ["dateOfBirth", "Date of birth"],
  ["gender", "Gender"],
  ["handicap", "Handicap"],
  ["joinedDate", "Date joined"],
  ["relationship", "Relationship"],
];

const show = (key: string, value: unknown): string => {
  if (value === null || value === undefined || value === "") return "—";
  if (key === "dateOfBirth" || key === "joinedDate") return formatDate(String(value), "d MMM yyyy");
  if (key === "gender") return humanize(String(value));
  return String(value);
};

const KIND_LABEL: Record<MemberChangeRequest["kind"], string> = {
  profile: "Profile update",
  add_member: "Add family member / colleague",
  plan: "Plan correction",
  join: "Asks to be added",
};

const CONFIRM: Record<MemberChangeRequest["kind"], [title: string, description: (name: string) => string]> = {
  profile: ["Apply these changes?", (name) => `${name}'s record is updated straight away.`],
  add_member: [
    "Add this person to the membership?",
    (name) => `An account is created under ${name} with the next Membership ID, covered by their membership.`,
  ],
  plan: ["Change this member's plan?", (name) => `${name}'s latest membership moves to the requested plan; anyone on their membership follows.`],
  join: [
    "Add this person as a member?",
    (name) => `${name} gets an account, a Membership ID and this year's membership on the plan they chose, marked unpaid until payment is confirmed.`,
  ],
};

/** For a join request the person isn't an account yet: their name is in the request. */
const requesterName = (request: MemberChangeRequest) =>
  request.kind === "join"
    ? fullName({
        title: request.changes?.title as string,
        firstName: request.changes?.firstName as string,
        middleName: request.changes?.middleName as string,
        lastName: request.changes?.lastName as string,
      })
    : fullName(request);

const fullName = (r: { title?: string | null; firstName?: string | null; middleName?: string | null; lastName?: string | null }) =>
  [r.title, r.firstName, r.middleName, r.lastName].filter(Boolean).join(" ") || "No name";

function Photo({ src, label }: { src?: string | null; label: string }) {
  return src ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt={label} className="size-12 rounded-full object-cover" />
  ) : (
    <span className="flex size-12 items-center justify-center rounded-full bg-muted text-[10px] text-muted-foreground">None</span>
  );
}

function RequestBody({ request }: { request: MemberChangeRequest }) {
  const changes = request.changes ?? {};
  if (request.kind === "plan") {
    return (
      <p className="text-sm">
        <span className="text-muted-foreground">Plan </span>
        <span className="text-muted-foreground line-through">{request.currentPlanName ?? "—"}</span>
        <span className="mx-1.5 text-muted-foreground">→</span>
        <span className="font-medium text-foreground">{request.requestedPlanName ?? "—"}</span>
      </p>
    );
  }
  if (request.kind === "join") {
    return (
      <div className="flex items-start gap-3">
        {request.photoUrl ? <Photo src={request.photoUrl} label="Photo" /> : null}
        <dl className="grid flex-1 grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          {FIELDS.filter(([key]) => key in changes && !["title", "firstName", "middleName", "lastName"].includes(key)).map(([key, label]) => (
            <div key={key}>
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="text-foreground">{show(key, changes[key])}</dd>
            </div>
          ))}
          <div>
            <dt className="text-xs text-muted-foreground">Plan</dt>
            <dd className="text-foreground">{request.requestedPlanName ?? "—"}</dd>
          </div>
          {typeof changes.note === "string" && changes.note ? (
            <div className="col-span-full">
              <dt className="text-xs text-muted-foreground">Note</dt>
              <dd className="whitespace-pre-wrap text-foreground">{changes.note}</dd>
            </div>
          ) : null}
        </dl>
      </div>
    );
  }
  if (request.kind === "add_member") {
    return (
      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-3">
          {request.photoUrl ? <Photo src={request.photoUrl} label="Photo" /> : null}
          <p className="text-sm font-medium text-foreground">
            {fullName({
              title: changes.title as string,
              firstName: changes.firstName as string,
              middleName: changes.middleName as string,
              lastName: changes.lastName as string,
            })}
          </p>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          {FIELDS.filter(([key]) => ["dateOfBirth", "gender", "relationship"].includes(key)).map(([key, label]) => (
            <div key={key}>
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="text-foreground">{show(key, changes[key])}</dd>
            </div>
          ))}
        </dl>
        {request.status === "pending" ? (
          <p className="text-xs text-muted-foreground">
            Will be issued {request.membershipNumber ? `${request.membershipNumber}/next` : "the main member's ID plus /next"}.
          </p>
        ) : null}
      </div>
    );
  }

  const current = request as unknown as Record<string, unknown>;
  const changed = FIELDS.filter(([key]) => key in changes);
  return (
    <div className="flex flex-col gap-2">
      {changed.length ? (
        <dl className="flex flex-col gap-1 text-sm">
          {changed.map(([key, label]) => (
            <div key={key} className="grid grid-cols-[8rem_1fr] gap-3">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="text-foreground">
                <span className="text-muted-foreground line-through">{show(key, current[key])}</span>
                <span className="mx-1.5 text-muted-foreground">→</span>
                <span className="font-medium">{show(key, changes[key])}</span>
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {request.photoUrl ? (
        <div className="flex items-center gap-2 text-sm">
          <span className="w-32 text-muted-foreground">Photo</span>
          <Photo src={request.profileImageUrl} label="Current photo" />
          <span className="text-muted-foreground">→</span>
          <Photo src={request.photoUrl} label="New photo" />
        </div>
      ) : null}
    </div>
  );
}

type Pending = { request: MemberChangeRequest; decision: "approve" | "reject" };

const EMAIL_IN_TEXT = /[^\s,;·<>]+@[^\s,;·<>]+\.[^\s,;·<>]+/;

/** The address to write to: the account's, else one typed into a join request. */
const requesterEmail = (request: MemberChangeRequest): string | null =>
  request.email || (request.contact ? (request.contact.match(EMAIL_IN_TEXT)?.[0] ?? null) : null);

const toRecipient = (request: MemberChangeRequest): MailRecipient => ({
  accountId: request.accountId ?? request.createdAccountId ?? null,
  email: requesterEmail(request),
  name: requesterName(request),
});

/** One line saying what the request asks for. */
function summarize(request: MemberChangeRequest): string {
  const changes = request.changes ?? {};
  if (request.kind === "plan") return `${request.currentPlanName ?? "—"} → ${request.requestedPlanName ?? "—"}`;
  if (request.kind === "join") return `Join on ${request.requestedPlanName ?? "a plan"}`;
  if (request.kind === "add_member") {
    const who = fullName({
      title: changes.title as string,
      firstName: changes.firstName as string,
      middleName: changes.middleName as string,
      lastName: changes.lastName as string,
    });
    return `${who}${changes.relationship ? ` (${show("relationship", changes.relationship)})` : ""}`;
  }
  const labels = FIELDS.filter(([key]) => key in changes).map(([, label]) => label);
  if (request.photoUrl) labels.push("Photo");
  return labels.length ? `Changes ${labels.join(", ").toLowerCase()}` : "Profile update";
}

const todayStart = () => new Date().toISOString().slice(0, 10);

export function MemberRequestsPanel({ canManage }: { canManage: boolean }): ReactElement {
  const [status, setStatus] = useUrlState("rstatus", "pending");
  const [kind, setKind] = useUrlState("rkind", "all");
  const [searchTerm, setSearchTerm] = useUrlState("rq", "");
  const [dateFrom, setDateFrom] = useUrlState("rfrom", "");
  const [dateTo, setDateTo] = useUrlState("rto", "");
  const [page, setPage] = useUrlNumber("rpage", 1);
  const [pageSize, setPageSize] = useUrlNumber("rsize", 25);
  const q = useDebouncedValue(searchTerm.trim());

  const query = useMemberChangeRequests({
    status: status as MemberChangeRequestStatus,
    kind: kind as MemberChangeRequestKind,
    q: q || undefined,
    dateFrom: dateFrom || undefined,
    dateTo: dateTo || undefined,
    page,
    pageSize,
  });
  const review = useReviewMemberChangeRequest();
  const [pending, setPending] = useState<Pending | null>(null);
  const [note, setNote] = useState("");
  const [detail, setDetail] = useState<MemberChangeRequest | null>(null);
  const [emailTo, setEmailTo] = useState<MailRecipient[] | null>(null);

  const open = (request: MemberChangeRequest, decision: Pending["decision"]) => {
    setNote("");
    setPending({ request, decision });
  };

  const submit = () => {
    if (!pending) return;
    review.mutate(
      { id: pending.request.id, decision: pending.decision, note },
      {
        onSuccess: () => {
          toast.success(pending.decision === "approve" ? "Approved and applied" : "Rejected");
          setPending(null);
          setDetail(null);
        },
        onError: (error) => toast.error(getErrorMessage(error, "Couldn't review the request")),
      },
    );
  };

  const items = query.data?.items ?? [];
  const confirm = pending ? CONFIRM[pending.request.kind] : null;
  const resetPage = () => setPage(1);

  const columns = useMemo<ColumnDef<MemberChangeRequest>[]>(
    () => [
      {
        id: "requester",
        header: "Requester",
        cell: ({ row }) => {
          const r = row.original;
          const accountId = r.accountId ?? r.createdAccountId;
          return (
            <div className="flex min-w-0 flex-col text-sm">
              <AccountLink accountId={accountId} className="truncate">{requesterName(r)}</AccountLink>
              {r.membershipNumber ? <span className="text-xs tabular-nums text-muted-foreground">{r.membershipNumber}</span> : null}
            </div>
          );
        },
      },
      { id: "kind", header: "Type", cell: ({ row }) => <span className="text-sm text-foreground">{KIND_LABEL[row.original.kind]}</span> },
      {
        id: "summary",
        header: "Request",
        cell: ({ row }) => <span className="block max-w-[20rem] truncate text-sm text-foreground">{summarize(row.original)}</span>,
      },
      {
        id: "contact",
        header: "Contact",
        cell: ({ row }) => {
          const r = row.original;
          const email = requesterEmail(r);
          const phone = r.phone;
          return (
            <div className="flex max-w-[16rem] flex-col text-xs text-muted-foreground">
              {email ? <span className="truncate">{email}</span> : null}
              {phone ? <span>{phone}</span> : null}
              {!email && !phone ? <span>{r.contact || "—"}</span> : null}
            </div>
          );
        },
      },
      {
        id: "submitted",
        header: "Submitted",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-sm text-muted-foreground" title={formatDate(row.original.createdAt, "d MMM yyyy, HH:mm")}>
            {formatRelative(row.original.createdAt)}
          </span>
        ),
      },
      {
        id: "status",
        header: "Status",
        cell: ({ row }) => {
          const r = row.original;
          return (
            <div className="flex flex-col gap-0.5">
              <StatusDot tone={r.status === "pending" ? "warn" : toneFor(r.status)}>{humanize(r.status)}</StatusDot>
              {r.status !== "pending" ? (
                <span className="text-xs text-muted-foreground">
                  {r.reviewedByName || (r.kind === "profile" ? "Member" : "Staff")} · {formatRelative(r.reviewedAt)}
                </span>
              ) : null}
            </div>
          );
        },
      },
      {
        id: "actions",
        header: "",
        cell: ({ row }) => {
          const r = row.original;
          const mailable = Boolean(r.accountId || r.createdAccountId || requesterEmail(r));
          return (
            <div className="flex justify-end gap-2" onClick={(event) => event.stopPropagation()}>
              {mailable && canManage ? (
                <Button variant="ghost" size="sm" onClick={() => setEmailTo([toRecipient(r)])}>
                  Email
                </Button>
              ) : null}
              {canManage && r.status === "pending" ? (
                <>
                  <Button variant="outline" size="sm" onClick={() => open(r, "reject")}>
                    Reject
                  </Button>
                  <Button size="sm" onClick={() => open(r, "approve")}>
                    Approve
                  </Button>
                </>
              ) : null}
            </div>
          );
        },
      },
    ],
    [canManage],
  );

  return (
    <div className="flex flex-col gap-4">
      {query.isError ? (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-border bg-card p-6 text-sm">
          <p className="text-red-700">{getErrorMessage(query.error, "Couldn't load requests. Try again.")}</p>
          <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <AppDataTable<MemberChangeRequest>
          data={items}
          columns={columns}
          isLoading={query.isLoading}
          onRowClick={setDetail}
          search={{
            value: searchTerm,
            onChange: (value) => {
              setSearchTerm(value);
              resetPage();
            },
            placeholder: "Search name, email, phone or membership no.",
          }}
          filters={
            <>
              <FilterSelect
                label="Status"
                value={status}
                onChange={(value) => {
                  setStatus(value);
                  resetPage();
                }}
                options={STATUS_OPTIONS}
              />
              <FilterSelect
                label="Type"
                value={kind}
                onChange={(value) => {
                  setKind(value);
                  resetPage();
                }}
                options={KIND_OPTIONS}
              />
              <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                From
                <input
                  type="date"
                  value={dateFrom}
                  max={dateTo || todayStart()}
                  onChange={(event) => {
                    setDateFrom(event.target.value);
                    resetPage();
                  }}
                  className="h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground"
                />
              </label>
              <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                To
                <input
                  type="date"
                  value={dateTo}
                  min={dateFrom || undefined}
                  max={todayStart()}
                  onChange={(event) => {
                    setDateTo(event.target.value);
                    resetPage();
                  }}
                  className="h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground"
                />
              </label>
            </>
          }
          selection={{
            getRowId: (r) => r.id,
            exportName: "membership-requests",
            exportRow: (r) => ({
              requester: requesterName(r),
              membership_no: r.membershipNumber ?? "",
              type: KIND_LABEL[r.kind],
              request: summarize(r),
              email: requesterEmail(r) ?? "",
              phone: r.phone ?? "",
              submitted: r.createdAt,
              status: r.status,
            }),
            actions: canManage
              ? (selected, clear) => {
                  const waiting = selected.filter((r) => r.status === "pending");
                  const mailable = selected.filter((r) => r.accountId || r.createdAccountId || requesterEmail(r));
                  return (
                    <>
                      {waiting.length > 0 ? (
                        <>
                          <BulkActionButton
                            rows={waiting}
                            label="Reject"
                            done="rejected"
                            note={{ label: "Reason (kept on each request)", placeholder: "Why these were rejected" }}
                            rowLabel={requesterName}
                            run={(r, text) => review.mutateAsync({ id: r.id, decision: "reject", note: text })}
                            onDone={clear}
                          />
                          <BulkActionButton
                            rows={waiting}
                            label="Approve"
                            done="approved"
                            variant="default"
                            description="Each request is applied to the member's record straight away."
                            note={{ label: "Note (optional)" }}
                            rowLabel={requesterName}
                            run={(r, text) => review.mutateAsync({ id: r.id, decision: "approve", note: text })}
                            onDone={clear}
                          />
                        </>
                      ) : null}
                      {mailable.length > 0 ? (
                        <Button variant="outline" size="sm" onClick={() => setEmailTo(mailable.map(toRecipient))}>
                          Email ({mailable.length})
                        </Button>
                      ) : null}
                    </>
                  );
                }
              : undefined,
          }}
          pagination={{
            page: query.data?.page ?? page,
            pageSize: query.data?.pageSize ?? pageSize,
            total: query.data?.total ?? items.length,
            onPageChange: setPage,
            onPageSizeChange: (size) => {
              setPageSize(size);
              resetPage();
            },
            showPageSizeControl: true,
          }}
          emptyState={{
            title: status === "pending" ? "No requests waiting for review" : "No requests",
            description: q || kind !== "all" || dateFrom || dateTo ? "Nothing matches the current search or filters." : undefined,
          }}
        />
      )}

      <AppDetailDialog
        open={detail !== null}
        onOpenChange={(next) => !next && setDetail(null)}
        title={detail ? requesterName(detail) : ""}
        description={detail ? `${KIND_LABEL[detail.kind]} · ${formatRelative(detail.createdAt)}` : undefined}
        sections={
          detail
            ? [
                { content: <RequestBody request={detail} /> },
                {
                  title: "Contact",
                  content: (
                    <p className="text-sm text-foreground">
                      {[requesterEmail(detail), detail.phone, detail.membershipNumber].filter(Boolean).join(" · ") || detail.contact || "—"}
                    </p>
                  ),
                },
                ...(detail.status !== "pending"
                  ? [
                      {
                        title: "Decision",
                        content: (
                          <p className="text-sm text-foreground">
                            {humanize(detail.status)} by {detail.reviewedByName || "staff"} · {formatRelative(detail.reviewedAt)}
                            {detail.reviewNote ? ` — “${detail.reviewNote}”` : ""}
                          </p>
                        ),
                      },
                    ]
                  : []),
              ]
            : []
        }
        actions={
          detail && canManage ? (
            <>
              {detail.accountId || detail.createdAccountId || requesterEmail(detail) ? (
                <Button variant="ghost" onClick={() => setEmailTo([toRecipient(detail)])}>
                  Email
                </Button>
              ) : null}
              {detail.status === "pending" ? (
                <>
                  <Button variant="outline" onClick={() => open(detail, "reject")}>
                    Reject
                  </Button>
                  <Button onClick={() => open(detail, "approve")}>Approve</Button>
                </>
              ) : null}
            </>
          ) : undefined
        }
      />

      <ConfirmShell
        open={pending !== null}
        onOpenChange={(next) => !next && setPending(null)}
        tone={pending?.decision === "reject" ? "danger" : "primary"}
        title={pending?.decision === "reject" ? "Reject this request?" : (confirm?.[0] ?? "")}
        description={
          pending?.decision === "reject"
            ? "Nothing changes on the member's record."
            : pending && confirm
              ? confirm[1](requesterName(pending.request))
              : ""
        }
        confirmLabel={pending?.decision === "reject" ? "Reject" : "Approve"}
        busy={review.isPending}
        onConfirm={submit}
      >
        <label htmlFor="review-note" className="text-xs font-semibold text-foreground">
          Note{pending?.decision === "reject" ? " (recommended)" : " (optional)"}
        </label>
        <textarea
          id="review-note"
          value={note}
          onChange={(event) => setNote(event.target.value)}
          rows={2}
          maxLength={1000}
          placeholder={pending?.decision === "reject" ? "Why it was rejected" : ""}
          disabled={review.isPending}
          className="w-full rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
      </ConfirmShell>

      <ComposeEmailDialog
        open={emailTo !== null}
        onOpenChange={(next) => !next && setEmailTo(null)}
        target={{ kind: "direct", recipients: emailTo ?? [] }}
      />
    </div>
  );
}
