"use client";

import { useEffect, useState, type KeyboardEvent } from "react";
import { Loader2, Search, X } from "lucide-react";

import type { MembershipAccount } from "@/api/schemas/membership.schema";
import { useSearchMembers } from "@/hooks/api/use-memberships";
import { cn } from "@/lib/utils";
import { formatName } from "../utils";
import { JoinDialog } from "./member-request-dialogs";

type MemberSearchSectionProps = {
  searchQuery: string;
  onSearchChange: (value: string) => void;
  /** Set once a member is picked; the result list hides until the query changes. */
  selectedPublicId?: string;
  onMemberSelect: (publicId: string) => void;
};

const fullName = (member: MembershipAccount) =>
  formatName(member.title ? `${member.title}.` : "", member.firstName, member.middleName, member.lastName);

export function MemberSearchSection({ searchQuery, onSearchChange, selectedPublicId, onMemberSelect }: MemberSearchSectionProps) {
  const [debouncedQuery, setDebouncedQuery] = useState(searchQuery.trim());
  const [highlighted, setHighlighted] = useState(-1);
  const [joinOpen, setJoinOpen] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(searchQuery.trim()), 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const results = useSearchMembers({ query: debouncedQuery, page: 1, pageSize: 20 });
  const members = (results.data?.items ?? []).filter((m) => m.publicId);
  const showResults = Boolean(debouncedQuery) && !selectedPublicId;

  const pick = (member: MembershipAccount) => {
    if (member.publicId) onMemberSelect(member.publicId);
    setHighlighted(-1);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (!showResults) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setHighlighted((i) => Math.min(i + 1, members.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setHighlighted((i) => Math.max(i - 1, -1));
    } else if (event.key === "Enter") {
      const member = members[highlighted] ?? members[0];
      if (member) pick(member);
    }
  };

  return (
    <section className="flex flex-col gap-3">
      <div className="relative">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <input
          value={searchQuery}
          onChange={(event) => {
            onSearchChange(event.target.value);
            setHighlighted(-1);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search by name"
          aria-label="Search members"
          role="combobox"
          aria-expanded={showResults}
          aria-controls="member-results"
          autoFocus={!selectedPublicId}
          className="h-12 w-full rounded-xl border border-input bg-card pl-10 pr-10 text-base text-foreground shadow-xs outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/30"
        />
        {results.isFetching ? (
          <Loader2 className="absolute right-3 top-1/2 size-4 -translate-y-1/2 animate-spin text-muted-foreground" />
        ) : searchQuery ? (
          <button
            type="button"
            onClick={() => onSearchChange("")}
            className="absolute right-2 top-1/2 inline-flex size-7 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Clear search"
          >
            <X className="size-4" />
          </button>
        ) : null}
      </div>

      {showResults ? (
        <div id="member-results" role="listbox" className="overflow-hidden rounded-xl border border-border bg-card">
          {results.isPending ? (
            <p className="px-4 py-3 text-sm text-muted-foreground">Searching…</p>
          ) : results.isError ? (
            <p className="px-4 py-3 text-sm text-muted-foreground">Couldn&apos;t search right now. Try again.</p>
          ) : members.length === 0 ? (
            <div className="flex flex-col items-start gap-1 px-4 py-3 text-sm">
              <p className="text-muted-foreground">No members match “{debouncedQuery}”.</p>
              <button
                type="button"
                onClick={() => setJoinOpen(true)}
                className="font-medium text-foreground underline-offset-4 hover:underline"
              >
                Not listed? Ask to be added
              </button>
            </div>
          ) : (
            <ul className="max-h-[60vh] divide-y divide-border overflow-y-auto">
              {members.map((member, index) => (
                <li key={member.publicId}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={index === highlighted}
                    onClick={() => pick(member)}
                    onMouseEnter={() => setHighlighted(index)}
                    className={cn(
                      "flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm transition-colors",
                      index === highlighted ? "bg-muted" : "hover:bg-muted/60",
                    )}
                  >
                    <span className="truncate font-medium text-foreground">{fullName(member)}</span>
                    {member.membershipNumber ? (
                      <span className="shrink-0 tabular-nums text-muted-foreground">{member.membershipNumber}</span>
                    ) : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}

      {!showResults && !selectedPublicId ? (
        <p className="text-sm text-muted-foreground">
          Can&apos;t find yourself?{" "}
          <button
            type="button"
            onClick={() => setJoinOpen(true)}
            className="font-medium text-foreground underline-offset-4 hover:underline"
          >
            Ask to be added
          </button>
        </p>
      ) : null}
      <JoinDialog open={joinOpen} onOpenChange={setJoinOpen} />
    </section>
  );
}
