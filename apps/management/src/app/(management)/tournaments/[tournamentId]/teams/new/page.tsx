import { CreateTournamentTeamPageClient } from "./team-create-page-client";

export default async function CreateTournamentTeamPage({
  params,
}: {
  params: Promise<{ tournamentId: string }>;
}) {
  const { tournamentId } = await params;
  return <CreateTournamentTeamPageClient tournamentId={tournamentId} />;
}

