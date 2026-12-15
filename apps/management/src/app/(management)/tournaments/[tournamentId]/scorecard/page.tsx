import { TournamentScorecardPageClient } from "../../tournament-route-clients";

export default async function TournamentScorecardPage({
  params,
}: {
  params: Promise<{ tournamentId: string }>;
}) {
  const { tournamentId } = await params;
  return <TournamentScorecardPageClient tournamentId={tournamentId} />;
}
