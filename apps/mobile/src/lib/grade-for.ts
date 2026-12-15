import type { HandicapGrade } from "@tyb/schema";

export function gradeFor(index: number | undefined): HandicapGrade {
  const i = index ?? 99;
  if (i <= 9) return "A";
  if (i <= 14) return "B";
  if (i <= 20) return "C";
  if (i <= 27) return "D";
  return "E";
}
