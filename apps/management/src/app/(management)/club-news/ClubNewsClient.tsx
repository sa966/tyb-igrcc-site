"use client";

import { PageTitle } from "@/components/ops/page-kit";
import { useUrlState } from "@/hooks/use-url-state";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { SelectionBar, useListSelection } from "@/components/ops/list-selection";
import { Checkbox } from "@/components/ui/checkbox";
import { approveClubNews, deleteClubNews, unpublishClubNews } from "@/api/agents/club-news";
import Link from "next/link";
import { AlertTriangle, MoreHorizontal, Newspaper, Pencil, Pin, Plus } from "lucide-react";

import {
  DISPLAY_STATUSES,
  POST_TYPES,
  type ClubNews,
  type ClubNewsDisplayStatus,
  type ClubNewsPostType,
} from "@/api/agents/club-news";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { FilterSelect } from "@/components/ui/filter-select";
import { useClubNewsList } from "@/hooks/api/use-club-news";
import { useMe } from "@/hooks/use-me";
import { getErrorMessage } from "@/lib/errors";
import { isAdminRole } from "@/lib/roles";
import { cn } from "@/lib/utils";

import { useNewsActions } from "./_components/news-actions";
import {
  displayStatusOf,
  formatLagos,
  POST_TYPE_CLASS,
  POST_TYPE_LABEL,
  postTypeOf,
  STATUS_CLASS,
  STATUS_LABEL,
} from "./_components/news-utils";
import { useCanManage } from "@/hooks/use-access";

const ALL = "all";

function Badge({ className, children }: { className: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide", className)}>
      {children}
    </span>
  );
}

function timeline(item: ClubNews, status: ClubNewsDisplayStatus): string {
  switch (status) {
    case "published":
      return `Published ${formatLagos(item.published_at)}${item.expires_at ? ` · expires ${formatLagos(item.expires_at)}` : ""}`;
    case "expired":
      return `Expired ${formatLagos(item.expires_at)}`;
    case "scheduled":
      return `Publishes ${formatLagos(item.publish_at)}`;
    case "pending_approval":
      return `Awaiting approval · requested for ${formatLagos(item.publish_at)}`;
    default:
      return `Draft · updated ${formatLagos(item.updated_at ?? item.created_at)}`;
  }
}

function typeDetail(item: ClubNews): string | null {
  const type = postTypeOf(item);
  if (type === "event") {
    if (item.event_cancelled_at) return "Event cancelled";
    const parts = [item.event_start ? formatLagos(item.event_start) : null, item.location];
    if (item.rsvp) parts.push(`Going · ${item.rsvp.going_count}${item.capacity ? `/${item.capacity}` : ""}`);
    return parts.filter(Boolean).join(" · ") || null;
  }
  if (type === "offer" && item.valid_until) return `Valid until ${formatLagos(item.valid_until, { dateStyle: "medium" })}`;
  if (type === "tournament") return item.tournament_name ?? null;
  return null;
}

/**
 * Club news: posts golfers read in the app's feed. Staff draft and schedule
 * (scheduled posts need an admin's approval); admins publish now, approve,
 * and flag urgent notices. Publishing notifies every active golfer once.
 */
export const ClubNewsClient = () => {
  const canManage = useCanManage();
  const { account } = useMe();
  const isAdmin = isAdminRole(account?.accountType);
  const [postType, setPostType] = useUrlState("type", ALL);
  const [status, setStatus] = useUrlState("status", ALL);

  const newsQuery = useClubNewsList({
    post_type: postType === ALL ? undefined : (postType as ClubNewsPostType),
    status: status === ALL ? undefined : (status as ClubNewsDisplayStatus),
  });
  const { actionsFor, dialogs } = useNewsActions({ isAdmin });
  const news = newsQuery.data ?? [];
  const pendingCount = news.filter((n) => displayStatusOf(n) === "pending_approval").length;
  const selection = useListSelection(news, (n) => n.id, () => canManage);
  const pick = (st: string) => selection.selected.filter((n) => displayStatusOf(n) === st);
  const afterBulk = () => {
    selection.clear();
    void newsQuery.refetch();
  };

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Club news"
        actions={
          canManage ? (
            <Button asChild>
              <Link href="/club-news/new">
                <Plus /> New post
              </Link>
            </Button>
          ) : null
        }
      />

      {isAdmin && pendingCount > 0 && status === ALL ? (
        <button
          type="button"
          onClick={() => setStatus("pending_approval")}
          className="flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-left text-sm text-amber-900"
        >
          <AlertTriangle className="h-4 w-4" aria-hidden />
          {pendingCount} post{pendingCount === 1 ? "" : "s"} waiting for your approval — show them
        </button>
      ) : null}

      <div className="flex flex-wrap items-center gap-4">
        <FilterSelect
          label="Type"
          value={postType}
          onChange={setPostType}
          options={[{ label: "All types", value: ALL }, ...POST_TYPES.map((t) => ({ label: t.label, value: t.value }))]}
        />
        <FilterSelect
          label="Status"
          value={status}
          onChange={setStatus}
          options={[{ label: "All statuses", value: ALL }, ...DISPLAY_STATUSES.map((s) => ({ label: s.label, value: s.value }))]}
        />
      </div>

      <div className="rounded-lg border border-border bg-card">
        {newsQuery.isLoading ? (
          <p className="p-6 text-sm text-muted-foreground">Loading…</p>
        ) : newsQuery.isError ? (
          <p className="p-6 text-sm text-red-600">{getErrorMessage(newsQuery.error, "Couldn't load club news")}</p>
        ) : news.length === 0 ? (
          <div className="flex flex-col items-center gap-2 p-10 text-center">
            <Newspaper className="h-6 w-6 text-muted-foreground" aria-hidden />
            <p className="text-sm text-muted-foreground">
              {postType === ALL && status === ALL ? "No posts yet. Write the first one." : "No posts match these filters."}
            </p>
          </div>
        ) : (
          <>
          {canManage ? (
            <SelectionBar
              count={selection.selected.length}
              total={news.length}
              allSelected={selection.allSelected}
              onToggleAll={selection.toggleAll}
              onClear={selection.clear}
            >
              {isAdmin && pick("pending_approval").length > 0 ? (
                <BulkActionButton
                  rows={pick("pending_approval")}
                  label="Approve"
                  done="approved"
                  rowLabel={(n) => n.title ?? n.id}
                  run={(n) => approveClubNews(n.id)}
                  onDone={afterBulk}
                />
              ) : null}
              {pick("published").length > 0 ? (
                <BulkActionButton
                  rows={pick("published")}
                  label="Unpublish"
                  done="unpublished"
                  rowLabel={(n) => n.title ?? n.id}
                  run={(n) => unpublishClubNews(n.id)}
                  onDone={afterBulk}
                />
              ) : null}
              <BulkActionButton
                rows={selection.selected}
                label="Delete"
                done="deleted"
                variant="destructive"
                rowLabel={(n) => n.title ?? n.id}
                run={(n) => deleteClubNews(n.id)}
                onDone={afterBulk}
              />
            </SelectionBar>
          ) : null}
          <ul className="divide-y divide-border">
            {news.map((item) => {
              const type = postTypeOf(item);
              const st = displayStatusOf(item);
              const actions = actionsFor(item);
              const primary = actions.filter((a) => a.primary);
              const rest = actions.filter((a) => !a.primary);
              const detail = typeDetail(item);
              const thumb = item.image_thumb_url || item.image_url;
              return (
                <li key={item.id} className="flex flex-wrap items-start gap-4 p-4">
                  {canManage ? (
                    <Checkbox
                      aria-label={`Select ${item.title ?? "post"}`}
                      checked={selection.isSelected(item)}
                      onCheckedChange={(on) => selection.toggle(item, on === true)}
                      className="mt-1"
                    />
                  ) : null}
                  {thumb ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={thumb} alt="" className="h-16 w-24 shrink-0 rounded-md object-cover" />
                  ) : (
                    <div className="flex h-16 w-24 shrink-0 items-center justify-center rounded-md bg-muted">
                      <Newspaper className="h-5 w-5 text-muted-foreground" aria-hidden />
                    </div>
                  )}
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      {item.is_pinned ? <Pin className="h-3.5 w-3.5 text-primary" aria-label="Pinned" /> : null}
                      <Link href={`/club-news/${item.id}`} className="text-sm font-semibold text-foreground hover:underline">
                        {item.title}
                      </Link>
                      <Badge className={POST_TYPE_CLASS[type]}>{POST_TYPE_LABEL[type]}</Badge>
                      <Badge className={STATUS_CLASS[st]}>{STATUS_LABEL[st]}</Badge>
                      {item.is_urgent ? <Badge className="border-red-200 bg-red-50 text-red-700">Urgent</Badge> : null}
                      {item.event_cancelled_at ? <Badge className="border-red-200 bg-red-50 text-red-700">Cancelled</Badge> : null}
                    </div>
                    {item.summary ? <p className="line-clamp-2 text-sm text-muted-foreground">{item.summary}</p> : null}
                    {detail ? <p className="text-xs font-medium text-foreground/80">{detail}</p> : null}
                    <p className="text-xs text-muted-foreground">
                      {timeline(item, st)}
                      {item.push_sent_at ? ` · golfers notified ${formatLagos(item.push_sent_at)}` : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    {primary.map((a) => (
                      <Button key={a.key} type="button" size="sm" variant={a.key === "attendees" ? "outline" : "default"} onClick={a.run}>
                        {a.icon} {a.label}
                      </Button>
                    ))}
                    {canManage ? (
                      <Button asChild variant="ghost" size="icon-sm" aria-label="Edit">
                        <Link href={`/club-news/${item.id}`}>
                          <Pencil />
                        </Link>
                      </Button>
                    ) : null}
                    {rest.length ? (
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button type="button" variant="ghost" size="icon-sm" aria-label="More actions">
                            <MoreHorizontal />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end" className="min-w-[13rem]">
                          {rest.map((a) => (
                            <DropdownMenuItem
                              key={a.key}
                              onSelect={() => a.run()}
                              className={cn("gap-2", a.danger && "text-red-600 focus:text-red-700")}
                            >
                              {a.icon} {a.label}
                            </DropdownMenuItem>
                          ))}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
          </>
        )}
      </div>

      {dialogs}
    </div>
  );
};
