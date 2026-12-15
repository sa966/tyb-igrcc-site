"use client";

import { DetailHeader } from "@/components/ops/detail-header";

import { AccountLink } from "@/components/ops/account-link";

import Link from "next/link";
import { useListReturnHref } from "@/hooks/use-list-navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowLeft, ExternalLink, Send } from "lucide-react";
import { toast } from "sonner";

import { EmptyState, Panel } from "@/components/ops/panel";
import { OpsButton, OpsSelectContent, OpsSelectTrigger } from "@/components/ops/controls";
import { Select, SelectItem, SelectValue } from "@/components/ui/select";
import { CheckboxField } from "@/components/ui/form-fields";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatCurrencySafe } from "@/lib/currency";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import { SUPPORT_STATUSES, type SupportStatus } from "@/api/schemas/support.schema";
import {
  useReplyToSupportRequest,
  useSupportRequest,
  useUpdateSupportStatus,
} from "@/hooks/api/use-support-requests";
import {
  STATUS_LABELS,
  categoryLabel,
  formatDateTime,
  formatRelative,
  statusLabel,
  statusTone,
} from "../support-labels";
import { useCanManage } from "@/hooks/use-access";

const MAX_BODY = 4000;

function toSentence(value?: string | null): string {
  if (!value) return "—";
  const text = value.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function DetailRows({ rows }: { rows: { label: string; value: React.ReactNode }[] }) {
  return (
    <dl className="divide-y divide-border text-sm">
      {rows.map((row) => (
        <div key={row.label} className="flex items-start justify-between gap-3 px-3 py-2">
          <dt className="text-xs text-muted-foreground">{row.label}</dt>
          <dd className="min-w-0 break-words text-right font-medium text-foreground">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SupportRequestDetailClient({ requestId }: { requestId: string }) {
  const canManage = useCanManage();
  const backHref = useListReturnHref("/support-requests");
  const query = useSupportRequest(requestId);
  const replyMutation = useReplyToSupportRequest();
  const statusMutation = useUpdateSupportStatus();
  const [reply, setReply] = useState("");
  const [markResolved, setMarkResolved] = useState(false);
  const threadEndRef = useRef<HTMLDivElement>(null);

  const request = query.data;
  const messageCount = request?.messages.length ?? 0;

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ block: "nearest" });
  }, [messageCount]);

  const sendReply = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = reply.trim();
    if (!request || !body) return;
    try {
      await replyMutation.mutateAsync({
        id: request.id,
        body,
        status: markResolved ? "resolved" : undefined,
      });
      toast.success(markResolved ? "Reply sent and request resolved" : "Reply sent to the golfer");
      setReply("");
      setMarkResolved(false);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not send the reply"));
    }
  };

  const changeStatus = async (status: string) => {
    if (!request || status === request.status) return;
    try {
      await statusMutation.mutateAsync({ id: request.id, status: status as SupportStatus });
      toast.success(`Marked as ${statusLabel(status).toLowerCase()}`);
    } catch (error) {
      toast.error(getErrorMessage(error, "Could not update the status"));
    }
  };

  const golfer = request?.golfer;
  const accountId = golfer?.id ?? request?.accountId;
  const booking = request?.booking;
  const payment = request?.payment;

  return (
    <div className="flex flex-col gap-6">
      <DetailHeader
        title={request ? `${request.reference} · ${request.subject}` : "Support request"}
        subtitle={
          request
            ? `${categoryLabel(request.category)} · opened ${formatDateTime(request.createdAt)}`
            : undefined
        }
        back={
          <Link href={backHref} replace className="inline-flex items-center gap-1 hover:text-foreground">
            <ArrowLeft className="size-3.5" /> Support
          </Link>
        }
      />

      <div className="flex flex-col gap-6">
        {!request ? (
          <div className="p-3">
            {query.isError ? (
              <div className="flex flex-col items-start gap-3 text-sm">
                <p className="text-red-700">{getErrorMessage(query.error, "Couldn't load this request")}</p>
                <OpsButton size="sm" variant="outline" onClick={() => void query.refetch()}>
                  Try again
                </OpsButton>
              </div>
            ) : (
              <EmptyState label={query.isLoading ? "Loading request…" : "Request not found."} />
            )}
          </div>
        ) : (
          <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
            <div className="flex min-w-0 flex-col gap-4">
              <Panel
                title="Conversation"
                actions={<StatusBadge tone={statusTone(request.status)}>{statusLabel(request.status)}</StatusBadge>}
              >
                <div className="flex max-h-[60vh] flex-col gap-3 overflow-y-auto p-3">
                  {request.messages.length === 0 && request.message ? (
                    <MessageBubble
                      isStaff={false}
                      author={<AccountLink accountId={accountId}>{golfer?.name || "Golfer"}</AccountLink>}
                      body={request.message}
                      at={request.createdAt}
                    />
                  ) : null}
                  {request.messages.map((m) => (
                    <MessageBubble
                      key={m.id}
                      isStaff={m.authorRole === "staff"}
                      author={m.authorRole === "staff" ? m.authorName || "Club staff" : (
                        <AccountLink accountId={accountId}>{m.authorName || golfer?.name || "Golfer"}</AccountLink>
                      )}
                      body={m.body}
                      at={m.createdAt}
                    />
                  ))}
                  <div ref={threadEndRef} />
                </div>
              </Panel>

              {canManage ? (
                <Panel title="Reply to golfer">
                  <form onSubmit={sendReply} className="flex flex-col gap-3 p-3">
                    <textarea
                      value={reply}
                      onChange={(e) => setReply(e.target.value.slice(0, MAX_BODY))}
                      rows={4}
                      placeholder="Write a reply. The golfer gets a push and in-app notification."
                      aria-label="Reply"
                      className="w-full resize-y rounded-md border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    />
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <CheckboxField
                        label="and mark as resolved"
                        checked={markResolved}
                        onChange={setMarkResolved}
                      />
                      <div className="flex items-center gap-3">
                        <span className="text-xs tabular-nums text-muted-foreground">
                          {reply.length}/{MAX_BODY}
                        </span>
                        <OpsButton
                          type="submit"
                          size="sm"
                          className="gap-1.5"
                          disabled={!reply.trim() || replyMutation.isPending}
                        >
                          <Send className="size-3.5" />
                          {replyMutation.isPending ? "Sending…" : "Send reply"}
                        </OpsButton>
                      </div>
                    </div>
                  </form>
                </Panel>
              ) : null}
            </div>

            <div className="flex min-w-0 flex-col gap-4">
              <Panel title="Status">
                <div className="flex flex-col gap-2 p-3">
                  <Select
                    value={request.status}
                    onValueChange={(value) => void changeStatus(value)}
                    disabled={!canManage || statusMutation.isPending}
                  >
                    <OpsSelectTrigger className="w-full" aria-label="Request status">
                      <SelectValue />
                    </OpsSelectTrigger>
                    <OpsSelectContent>
                      {SUPPORT_STATUSES.map((s) => (
                        <SelectItem key={s} value={s}>
                          {STATUS_LABELS[s]}
                        </SelectItem>
                      ))}
                    </OpsSelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    Last activity {formatRelative(request.lastMessageAt ?? request.updatedAt)}
                    {request.resolvedAt ? ` · resolved ${formatDateTime(request.resolvedAt)}` : ""}
                  </p>
                </div>
              </Panel>

              <Panel title="Golfer">
                <DetailRows
                  rows={[
                    { label: "Name", value: <AccountLink accountId={accountId}>{golfer?.name || (accountId ? "View account" : "—")}</AccountLink> },
                    {
                      label: "Email",
                      value: golfer?.email ? (
                        <a href={`mailto:${golfer.email}`} className="text-primary hover:underline">
                          {golfer.email}
                        </a>
                      ) : (
                        "—"
                      ),
                    },
                    {
                      label: "Phone",
                      value: golfer?.phone ? (
                        <a href={`tel:${golfer.phone}`} className="text-primary hover:underline">
                          {golfer.phone}
                        </a>
                      ) : (
                        "—"
                      ),
                    },
                    { label: "Membership ID", value: golfer?.tybid ? `TYB/${golfer.tybid}` : "—" },
                  ]}
                />
              </Panel>

              {booking || request.bookingId ? (
                <Panel title="Linked booking">
                  <DetailRows
                    rows={[
                      { label: "Reference", value: booking?.bookingReference || "—" },
                      {
                        label: "Tee time",
                        value: [booking?.teeDate, booking?.teeTime?.slice(0, 5)].filter(Boolean).join(" ") || "—",
                      },
                      { label: "Total", value: formatCurrencySafe(booking?.totalPrice) },
                      { label: "Status", value: toSentence(booking?.bookingStatus) },
                    ]}
                  />
                </Panel>
              ) : null}

              {payment || request.paymentId ? (
                <Panel
                  title="Linked payment"
                  actions={
                    payment?.reference ? (
                      <Link
                        href={`/payments?q=${encodeURIComponent(payment.reference)}`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                      >
                        Payments <ExternalLink className="size-3" />
                      </Link>
                    ) : null
                  }
                >
                  <DetailRows
                    rows={[
                      { label: "Reference", value: payment?.reference || "—" },
                      { label: "Amount", value: formatCurrencySafe(payment?.amount) },
                      { label: "Status", value: toSentence(payment?.status) },
                    ]}
                  />
                </Panel>
              ) : null}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function MessageBubble({
  isStaff,
  author,
  body,
  at,
}: {
  isStaff: boolean;
  author: ReactNode;
  body: string;
  at?: string | null;
}) {
  return (
    <div className={cn("flex flex-col gap-1", isStaff ? "items-end" : "items-start")}>
      <div
        className={cn(
          "max-w-[85%] whitespace-pre-wrap break-words rounded-lg px-3 py-2 text-sm",
          isStaff ? "bg-primary text-primary-foreground" : "border border-border bg-muted text-foreground",
        )}
      >
        {body}
      </div>
      <span className="text-[11px] text-muted-foreground">
        {author}
        {isStaff ? " (staff)" : ""} · <span title={formatDateTime(at)}>{formatRelative(at)}</span>
      </span>
    </div>
  );
}
