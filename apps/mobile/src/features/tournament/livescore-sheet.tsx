import React, { useEffect, useRef } from "react";
import { View } from "react-native";
import {
  BottomSheetBackdrop,
  BottomSheetModal,
  BottomSheetModalProvider,
  BottomSheetScrollView,
  type BottomSheetBackdropProps,
} from "@gorhom/bottom-sheet";
import { X } from "lucide-react-native";
import { IconButton, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { StandingsPanel } from "./standings-panel";
import { useTournamentStandings } from "./use-standings";

export interface LivescoreSheetProps {
  tournamentId: string;
  tournamentName: string;
  onClose: () => void;
  /** Jump straight to a round's columns. */
  initialRound?: number | null;
}

/**
 * Bottom sheet wrapper around the live standings table.
 *
 * Mounted conditionally by the dashboard: the caller keeps the socket closed
 * until the sheet is actually opened, which matters because this screen is on
 * the home tab and would otherwise hold a websocket open for the whole session.
 *
 * Carries its own `BottomSheetModalProvider` because the app root doesn't mount
 * one — same approach as `book-summary.tsx`.
 */
function LivescoreSheetContent({
  tournamentId,
  tournamentName,
  onClose,
  initialRound = null,
}: LivescoreSheetProps) {
  const sheetRef = useRef<BottomSheetModal>(null);
  const standings = useTournamentStandings(tournamentId, tournamentName);

  useEffect(() => {
    sheetRef.current?.present();
  }, []);

  useEffect(() => {
    if (initialRound != null) standings.setRoundFilter(initialRound);
    // Only on mount — later round changes come from the chips.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <BottomSheetModal
      ref={sheetRef}
      index={1}
      snapPoints={["55%", "92%"]}
      keyboardBehavior="interactive"
      keyboardBlurBehavior="restore"
      enablePanDownToClose
      backgroundStyle={{
        backgroundColor: semantic.colors.background,
        borderTopLeftRadius: radius.xl4,
        borderTopRightRadius: radius.xl4,
      }}
      handleIndicatorStyle={{ backgroundColor: semantic.colors.borderLight }}
      backdropComponent={(props: BottomSheetBackdropProps) => (
        <BottomSheetBackdrop
          {...props}
          disappearsOnIndex={-1}
          appearsOnIndex={0}
          opacity={0.4}
          pressBehavior="close"
        />
      )}
      onDismiss={onClose}
    >
      <BottomSheetScrollView
        contentContainerStyle={{
          paddingHorizontal: spacing.xl,
          paddingBottom: spacing.xl * 2,
        }}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: spacing.mdg,
            marginBottom: spacing.mdg,
          }}
        >
          <View style={{ flex: 1 }}>
            <Text variant="caption" tone="textMuted" style={{ fontWeight: "700" }}>
              LIVE STANDINGS
            </Text>
            <Text variant="heading" numberOfLines={2}>
              {standings.tournamentName}
            </Text>
          </View>
          <IconButton
            icon={X}
            label="Close live standings"
            onPress={() => sheetRef.current?.dismiss()}
          />
        </View>

        <StandingsPanel compact {...standings} />
      </BottomSheetScrollView>
    </BottomSheetModal>
  );
}

export function LivescoreSheet(props: LivescoreSheetProps) {
  return (
    <BottomSheetModalProvider>
      <LivescoreSheetContent {...props} />
    </BottomSheetModalProvider>
  );
}
