import React from "react";
import { router } from "expo-router";
import { CalendarPlus, ExternalLink, Trophy } from "lucide-react-native";
import { Button } from "@tyb/ui-native";
import type { ClubNews, ClubNewsCta } from "@tyb/schema";
import { isOfferEnded, postType, safeLink } from "./format";
import { openNewsLink } from "./links";

/** The post's action button, or the implied "Register" for tournament posts. */
export function resolveCta(item: ClubNews): ClubNewsCta | null {
  if (item.cta && item.cta.type) return item.cta;
  if (postType(item) === "tournament" && item.tournament_id) {
    return { type: "open_tournament", label: "Register", tournament_id: item.tournament_id };
  }
  return null;
}

function runCta(cta: ClubNewsCta, item: ClubNews) {
  switch (cta.type) {
    case "book_tee_time":
      router.push("/player/book" as never);
      return;
    case "open_tournament": {
      const tournamentId = cta.tournament_id || item.tournament_id;
      if (!tournamentId) return;
      router.push({ pathname: "/player/tournament-detail", params: { tournamentId, tournamentName: item.tournament_name ?? "" } } as never);
      return;
    }
    case "external_url":
      void openNewsLink(cta.url);
      return;
    default:
      return;
  }
}

export function NewsCta({ item }: { item: ClubNews }) {
  const cta = resolveCta(item);
  if (!cta) return null;
  if (cta.type === "external_url" && !safeLink(cta.url)) return null;
  if (cta.type === "open_tournament" && !(cta.tournament_id || item.tournament_id)) return null;
  const ended = postType(item) === "offer" && isOfferEnded(item);
  const icon = cta.type === "external_url" ? ExternalLink : cta.type === "open_tournament" ? Trophy : CalendarPlus;
  const label = ended ? "Offer ended" : cta.label?.trim() || (cta.type === "book_tee_time" ? "Book a tee time" : cta.type === "open_tournament" ? "Register" : "Learn more");
  return (
    <Button
      tone={postType(item) === "offer" ? "accent" : "brand"}
      size="lg"
      label={label}
      icon={ended ? undefined : icon}
      disabled={ended}
      onPress={() => runCta(cta, item)}
      accessibilityHint={cta.type === "external_url" ? "Opens a website outside the app" : undefined}
    />
  );
}
