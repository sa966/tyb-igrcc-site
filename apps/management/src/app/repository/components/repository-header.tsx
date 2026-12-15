"use client";

import Image from "next/image";
import Link from "next/link";
import { Moon, Sun, Trophy } from "lucide-react";

import { APP_ASSETS, APP_STRINGS } from "@/constants/app-strings";

const ICON_BUTTON =
  "inline-flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground";

export function RepositoryHeader({ isDark, onToggleTheme }: { isDark?: boolean; onToggleTheme?: () => void }) {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-background/90 backdrop-blur">
      <div className="mx-auto flex h-14 w-full max-w-5xl items-center justify-between gap-3 px-4 md:px-6">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="relative size-8 shrink-0 overflow-hidden rounded-md bg-white">
            <Image
              src={APP_ASSETS.logo}
              alt={`${APP_STRINGS.organizationShortName} logo`}
              fill
              sizes="32px"
              className="object-contain"
              priority
            />
          </span>
          <h1 className="truncate text-sm font-medium text-foreground">{APP_STRINGS.organizationFullName}</h1>
        </div>

        <div className="flex items-center gap-0.5">
          <Link
            href="/scoreboard"
            target="_blank"
            rel="noopener noreferrer"
            prefetch={false}
            className={ICON_BUTTON}
            aria-label="Live scoreboard"
            title="Live scoreboard"
          >
            <Trophy className="size-4" />
          </Link>
          {onToggleTheme ? (
            <button
              type="button"
              className={ICON_BUTTON}
              onClick={onToggleTheme}
              aria-label={isDark ? "Light mode" : "Dark mode"}
              title={isDark ? "Light mode" : "Dark mode"}
            >
              {isDark ? <Sun className="size-4" /> : <Moon className="size-4" />}
            </button>
          ) : null}
        </div>
      </div>
    </header>
  );
}
