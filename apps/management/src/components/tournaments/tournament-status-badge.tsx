import { StatusBadge, type StatusBadgeTone } from "@/components/ui/status-badge";

/** Tournament.status -> badge tone, shared so the two tournament pages agree on it. */
export function TournamentStatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  const tone: StatusBadgeTone =
    normalized === "open_registration" || normalized === "in_progress"
      ? "success"
      : normalized === "cancelled"
        ? "destructive"
        : normalized === "registration_closed"
          ? "accent"
          : "neutral";

  const label = normalized.replaceAll("_", " ");
  const sentenceCase = label.charAt(0).toUpperCase() + label.slice(1);
  return <StatusBadge tone={tone}>{sentenceCase}</StatusBadge>;
}
