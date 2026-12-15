import { TournamentEditorPageClient } from "../../tournament-route-clients";

export default async function TournamentEditPage({
  params,
}: {
  params: Promise<{ tournamentId: string }>;
}) {
  const { tournamentId } = await params;
  return (
    <TournamentEditorPageClient
      mode="edit"
      tournamentId={tournamentId}
    />
  );
}
