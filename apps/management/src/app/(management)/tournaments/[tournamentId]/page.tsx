import { TournamentDetailsPageClient } from "../tournament-route-clients";

export default async function TournamentDetailsPage({
  params,
}: {
  params: Promise<{ tournamentId: string }>;
}) {
  const { tournamentId } = await params;
  return <TournamentDetailsPageClient tournamentId={tournamentId} />;
}
