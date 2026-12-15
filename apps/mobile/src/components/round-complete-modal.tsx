import React, { useEffect, useRef } from "react";
import { Animated, Modal, View, type DimensionValue } from "react-native";
import { Trophy } from "lucide-react-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { Button, Text } from "@tyb/ui-native";

interface ConfettiPiece {
  left: number;
  width: number;
  height: number;
  color: string;
  duration: number;
  delay: number;
  rotateEnd: number;
  progress: Animated.Value;
}

const CONFETTI_COLORS = ["#C9962B", "#F6F2E9", "#6BA83A", "#FFFFFF", "#E4572E", "#4CC9F0"];

function buildConfetti(count: number, width: number): ConfettiPiece[] {
  return Array.from({ length: count }, () => {
    const progress = new Animated.Value(0);
    return {
      left: Math.random() * width,
      width: 6 + Math.random() * 5,
      height: 8 + Math.random() * 6,
      color: CONFETTI_COLORS[Math.floor(Math.random() * CONFETTI_COLORS.length)],
      duration: 2200 + Math.random() * 1800,
      delay: Math.random() * 1400,
      rotateEnd: 360 + Math.random() * 540,
      progress,
    };
  });
}

function runConfetti(pieces: ConfettiPiece[], height: number) {
  for (const piece of pieces) {
    piece.progress.stopAnimation();
    piece.progress.setValue(0);
    Animated.loop(
      Animated.sequence([
        Animated.delay(piece.delay),
        Animated.timing(piece.progress, {
          toValue: 1,
          duration: piece.duration,
          useNativeDriver: true,
        }),
      ])
    ).start();
  }
  return () => pieces.forEach((p) => p.progress.stopAnimation());
}

export interface RoundCompleteModalProps {
  visible: boolean;
  courseName: string;
  holes: number;
  players: string[];
  onViewScoreboard: () => void;
  onFinish: () => void;
}

/**
 * Round-complete celebration, modeled on the golfng "Round Complete!" dialog:
 * a full-bleed confetti burst behind a brand-green card with a trophy, player
 * chips, and primary CTA to the scoreboard.
 */
export function RoundCompleteModal({
  visible,
  courseName,
  holes,
  players,
  onViewScoreboard,
  onFinish,
}: RoundCompleteModalProps) {
  const piecesRef = useRef<ConfettiPiece[]>([]);
  const heightRef = useRef(0);
  const widthRef = useRef(400);
  const stopRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    if (!visible) return;
    if (piecesRef.current.length === 0) {
      piecesRef.current = buildConfetti(44, widthRef.current);
    }
    stopRef.current = runConfetti(piecesRef.current, heightRef.current);
    return () => stopRef.current?.();
  }, [visible]);

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onFinish}>
      <View
        style={{ flex: 1, backgroundColor: "rgba(9,20,15,0.55)", alignItems: "center", justifyContent: "center", padding: spacing.xl }}
        onLayout={(e) => {
          heightRef.current = e.nativeEvent.layout.height;
          widthRef.current = e.nativeEvent.layout.width;
          if (piecesRef.current.length === 0 && visible) {
            piecesRef.current = buildConfetti(44, widthRef.current);
            stopRef.current = runConfetti(piecesRef.current, heightRef.current);
          }
        }}
      >
        {piecesRef.current.map((p, i) => (
          <Animated.View
            key={i}
            pointerEvents="none"
            style={{
              position: "absolute",
              left: p.left as DimensionValue,
              top: -20,
              width: p.width,
              height: p.height,
              borderRadius: 2,
              backgroundColor: p.color,
              opacity: p.progress.interpolate({
                inputRange: [0, 0.75, 1],
                outputRange: [1, 1, 0],
              }),
              transform: [
                {
                  translateY: p.progress.interpolate({
                    inputRange: [0, 1],
                    outputRange: [0, heightRef.current + 40],
                  }),
                },
                {
                  rotate: p.progress.interpolate({
                    inputRange: [0, 1],
                    outputRange: ["0deg", `${p.rotateEnd}deg`],
                  }),
                },
              ],
            }}
          />
        ))}

        <View
          style={{
            width: "100%",
            borderRadius: radius.xl3,
            backgroundColor: semantic.colors.brand,
            borderWidth: 1,
            borderColor: "rgba(255,255,255,0.18)",
            padding: spacing.xl,
            alignItems: "center",
            overflow: "hidden",
          }}
        >
          <View
            style={{
              width: 72,
              height: 72,
              borderRadius: 36,
              backgroundColor: "rgba(255,255,255,0.15)",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Trophy size={34} color="#FFC94D" strokeWidth={2} />
          </View>

          <Text
            variant="heading"
            style={{ color: semantic.colors.textInverse, fontWeight: "800", marginTop: spacing.mdg, textAlign: "center" }}
          >
            Round complete
          </Text>
          <Text
            variant="body"
            style={{ color: "rgba(255,255,255,0.9)", textAlign: "center", marginTop: spacing.smd, lineHeight: 20 }}
          >
            You finished {holes} holes at {courseName}.
          </Text>

          <View
            style={{
              flexDirection: "row",
              flexWrap: "wrap",
              gap: spacing.smd,
              justifyContent: "center",
              marginTop: spacing.lgx,
            }}
          >
            {players.map((name) => (
              <View
                key={name}
                style={{
                  backgroundColor: "rgba(255,255,255,0.15)",
                  borderRadius: radius.full,
                  paddingHorizontal: spacing.mdg,
                  paddingVertical: spacing.smd,
                }}
              >
                <Text variant="caption" style={{ color: semantic.colors.textInverse, fontWeight: "700" }}>
                  {name}
                </Text>
              </View>
            ))}
          </View>

          <View style={{ alignSelf: "stretch", marginTop: spacing.lgx, gap: spacing.mdg }}>
            <Button label="View scoreboard" icon={Trophy} onPress={onViewScoreboard} />
            <Button label="Finish round" tone="ghost" onPress={onFinish} />
          </View>
        </View>
      </View>
    </Modal>
  );
}
