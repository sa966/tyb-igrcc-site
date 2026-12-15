"use client";

import { Suspense, useEffect, useState, type ReactElement } from "react";

import { usePublicMemberByPublicId } from "@/hooks/api/use-memberships";
import { useUrlState } from "@/hooks/use-url-state";

import { RepositoryHeader } from "./components/repository-header";
import { MemberSearchSection } from "./components/member-search-section";
import { MemberDetailsSection } from "./components/member-details-section";

const THEME_KEY = "tyb_repository_theme";

export default function RepositoryPage(): ReactElement {
  return (
    <Suspense fallback={<div className="min-h-dvh bg-background" />}>
      <RepositoryPageContent />
    </Suspense>
  );
}

function RepositoryPageContent(): ReactElement {
  const [searchQuery, setSearchQuery] = useUrlState("q", "");
  // Members are identified by their opaque public id; TYBIDs are never
  // exposed on this public page.
  const [activePublicId, setActivePublicId] = useUrlState("member", "");
  const memberQuery = usePublicMemberByPublicId(activePublicId || undefined);

  const [isDark, setIsDark] = useState(false);
  // Read after mount so the server render and first client render match.
  useEffect(() => {
    try {
      if (window.localStorage.getItem(THEME_KEY) === "dark") setIsDark(true);
    } catch {
      // storage blocked: stay light
    }
  }, []);
  // On <html>, so dialogs (rendered outside this tree) follow the theme too.
  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
    return () => document.documentElement.classList.remove("dark");
  }, [isDark]);
  const toggleTheme = () => {
    setIsDark(!isDark);
    try {
      window.localStorage.setItem(THEME_KEY, isDark ? "light" : "dark");
    } catch {
      // storage blocked: theme just won't be remembered
    }
  };

  const hasMember = Boolean(activePublicId);

  return (
    <div className="min-h-dvh bg-background text-foreground">
      <RepositoryHeader isDark={isDark} onToggleTheme={toggleTheme} />
      <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 pb-16 pt-8 md:pt-14">
        {!hasMember ? (
          <div className="flex flex-col gap-1.5">
            <h2 className="text-2xl font-semibold tracking-tight">Member repository</h2>
            <p className="text-sm text-muted-foreground">
              Find a member by name. Members can keep their details up to date here.
            </p>
          </div>
        ) : null}

        <MemberSearchSection
          searchQuery={searchQuery}
          onSearchChange={(value) => {
            setSearchQuery(value);
            setActivePublicId("");
          }}
          selectedPublicId={activePublicId}
          onMemberSelect={setActivePublicId}
        />

        {hasMember ? (
          <MemberDetailsSection
            key={activePublicId}
            memberDetail={memberQuery.data}
            isLoading={memberQuery.isFetching && !memberQuery.data}
            isError={memberQuery.isError}
            onOpenMember={(publicId) => {
              setActivePublicId(publicId);
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          />
        ) : null}
      </main>
    </div>
  );
}
