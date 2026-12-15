import { TournamentParticipantOnboardingPageClient } from "@/features/tournaments/components/tournament-participant-onboarding-page";

export default async function TournamentParticipantOnboardingPage({
  params,
}: {
  params: Promise<{ tournamentId: string }>;
}) {
  const { tournamentId } = await params;
  return <TournamentParticipantOnboardingPageClient tournamentId={tournamentId} />;
}

