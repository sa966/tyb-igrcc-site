export const GOLF_OPERATION_SECTIONS = [
  {
    id: "teeSheet" as const,
    label: "Tee sheet",
    pages: [
      { label: "Check-in", href: "/starter" },
      { label: "Schedule", href: "/tee-times" },
    ],
  },
  {
    id: "rounds" as const,
    label: "Rounds",
    pages: [{ label: "App rounds", href: "/rounds" }],
  },
  {
    id: "tournaments" as const,
    label: "Tournaments",
    pages: [
      { label: "Events", href: "/tournaments" },
      { label: "Live scoring", href: "/marshal" },
    ],
  },
  { id: "course" as const, label: "Course setup", pages: [{ label: "Course setup", href: "/scorecards" }] },
];

export const GOLF_OPERATION_PATHS = GOLF_OPERATION_SECTIONS.flatMap(({ pages }) =>
  pages.map(({ href }) => href),
);

export function golfOperationSectionForPath(pathname: string) {
  return GOLF_OPERATION_SECTIONS.find(({ pages }) =>
    pages.some(({ href }) => pathname === href || pathname.startsWith(`${href}/`)),
  );
}
