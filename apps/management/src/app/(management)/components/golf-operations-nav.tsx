"use client";

import Link from "next/link";
import { CalendarDays, Flag, Map, Trophy } from "lucide-react";

import type { MyAccess } from "@/api/agents/access";
import { GOLF_OPERATION_SECTIONS, golfOperationSectionForPath } from "@/lib/golf-operations";
import { canAccessRoute } from "@/lib/roles";

const SECTION_ICONS = {
  teeSheet: CalendarDays,
  rounds: Flag,
  tournaments: Trophy,
  course: Map,
};

export function GolfOperationsNav({ access, pathname }: {
  access: MyAccess | undefined;
  pathname: string;
}) {
  const currentSection = golfOperationSectionForPath(pathname);
  if (!currentSection || (access && !canAccessRoute(access, pathname))) return null;

  const sections = GOLF_OPERATION_SECTIONS.flatMap((section) => {
    const page = section.pages.find(({ href }) => canAccessRoute(access, href));
    return page ? [{ ...section, href: page.href }] : [];
  });
  const pages = currentSection.pages.filter(({ href }) => canAccessRoute(access, href));

  return (
    <div className="golf-masthead print:hidden">
      <div className="golf-masthead-cover">
        <p className="golf-masthead-name">Golf operations</p>
      </div>
      {sections.length > 0 ? (
        <div className="golf-navigation">
          <nav aria-label="Golf operations" className="golf-sections">
            {sections.map((section) => {
              const Icon = SECTION_ICONS[section.id];
              return (
                <Link key={section.id} href={section.href} aria-current={section.id === currentSection.id ? "page" : undefined}>
                  <Icon aria-hidden="true" />
                  {section.label}
                </Link>
              );
            })}
          </nav>
          {pages.length > 1 ? (
            <nav aria-label={currentSection.label} className="golf-section-views">
              {pages.map(({ href, label }) => (
                <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}>
                  {label}
                </Link>
              ))}
            </nav>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
