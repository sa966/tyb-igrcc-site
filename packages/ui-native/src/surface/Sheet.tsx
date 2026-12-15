import { useEffect, useRef, useState } from "react";
import {
  Animated,
  Dimensions,
  Easing,
  Modal,
  PanResponder,
  Pressable,
  View,
  type LayoutChangeEvent,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { projectMomentum, radius, rubberband, semantic, shadows, spacing, springs } from "@tyb/tokens";
import { Text } from "../primitives/Text";
import { useReduceMotion } from "../motion/useReduceMotion";

export interface SheetProps {
  visible: boolean;
  onClose: () => void;
  title?: string;
  children: React.ReactNode;
  /** Sheet height fraction (0..1). */
  height?: number;
  style?: StyleProp<ViewStyle>;
}

/** Drag distance (pt) before the handle commits to a vertical drag. */
const DRAG_HYSTERESIS = 6;

/**
 * Bottom sheet over a dimming scrim. Used for walk-in booking, check-in,
 * add-player flows.
 *
 * Motion: the scrim fades while the sheet springs up from the bottom edge
 * and leaves the same way. The handle/title area can be dragged: the sheet
 * tracks the finger 1:1, resists being pulled up, and on release goes where
 * the flick was heading (projected momentum) — dismissed, or springing back
 * with the finger's velocity. Every animation starts from the sheet's
 * current position, so it can be grabbed mid-flight. Reduce Motion fades.
 */
export function Sheet({ visible, onClose, title, children, height = 0.75, style }: SheetProps) {
  const reduceMotion = useReduceMotion();
  const [mounted, setMounted] = useState(visible);
  if (visible && !mounted) setMounted(true);

  const fallbackHeight = Dimensions.get("window").height * height;
  const sheetHeight = useRef(fallbackHeight);
  /** 0 = fully open; sheetHeight = fully off-screen below. */
  const [offset] = useState(() => new Animated.Value(fallbackHeight));
  const [scrim] = useState(() => new Animated.Value(0));
  const releaseVelocity = useRef(0);
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!mounted) return;
    const velocity = releaseVelocity.current;
    releaseVelocity.current = 0;
    if (reduceMotion) {
      offset.setValue(0);
      Animated.timing(scrim, { toValue: visible ? 1 : 0, duration: 180, useNativeDriver: true }).start(({ finished }) => {
        if (finished && !visible) setMounted(false);
      });
      return;
    }
    Animated.parallel([
      Animated.spring(offset, {
        toValue: visible ? 0 : sheetHeight.current,
        velocity,
        ...springs.sheet,
        restDisplacementThreshold: 0.5,
        restSpeedThreshold: 0.5,
        useNativeDriver: true,
      }),
      Animated.timing(scrim, {
        toValue: visible ? 1 : 0,
        duration: visible ? 260 : 200,
        easing: Easing.out(Easing.quad),
        useNativeDriver: true,
      }),
    ]).start(({ finished }) => {
      if (finished && !visible) setMounted(false);
    });
  }, [visible, mounted, reduceMotion, offset, scrim]);

  // Built once; its callbacks only read refs/animated values when a gesture
  // fires, never during render (the compiler can't see that through
  // PanResponder.create).
  // eslint-disable-next-line react-hooks/refs
  const [pan] = useState(() =>
      PanResponder.create({
        onMoveShouldSetPanResponder: (_e, g) => Math.abs(g.dy) > DRAG_HYSTERESIS && Math.abs(g.dy) > Math.abs(g.dx),
        onPanResponderGrant: () => {
          offset.stopAnimation();
        },
        onPanResponderMove: (_e, g) => {
          offset.setValue(g.dy >= 0 ? g.dy : -rubberband(-g.dy, sheetHeight.current));
        },
        onPanResponderRelease: (_e, g) => {
          const velocity = g.vy * 1000; // pt/s
          const projected = g.dy + projectMomentum(velocity);
          if (g.dy > 0 && projected > sheetHeight.current / 2) {
            releaseVelocity.current = velocity;
            onCloseRef.current();
            return;
          }
          Animated.spring(offset, { toValue: 0, velocity, ...springs.momentum, useNativeDriver: true }).start();
        },
        onPanResponderTerminate: () => {
          Animated.spring(offset, { toValue: 0, ...springs.sheet, useNativeDriver: true }).start();
        },
      }),
  );

  const handleLayout = (e: LayoutChangeEvent) => {
    sheetHeight.current = e.nativeEvent.layout.height || fallbackHeight;
  };

  return (
    <Modal visible={mounted} transparent animationType="none" onRequestClose={onClose} statusBarTranslucent>
      <View style={{ flex: 1, justifyContent: "flex-end" }}>
        <Animated.View
          pointerEvents="none"
          style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: semantic.colors.overlay, opacity: scrim }}
        />
        <Pressable style={{ flex: 1 }} onPress={onClose} accessibilityRole="button" accessibilityLabel="Close sheet" />
        <Animated.View
          onLayout={handleLayout}
          style={[
            {
              borderTopLeftRadius: radius.xl4,
              borderTopRightRadius: radius.xl4,
              backgroundColor: semantic.colors.surface,
              paddingHorizontal: spacing.xl,
              paddingBottom: spacing.xl5,
              height: `${height * 100}%`,
              ...shadows.sheet,
            },
            style,
            reduceMotion ? { opacity: scrim } : { transform: [{ translateY: offset }] },
          ]}
        >
          <View {...pan.panHandlers} style={{ paddingTop: spacing.lgx }}>
            <View
              accessibilityRole="adjustable"
              accessibilityLabel="Drag down to close"
              style={{
                alignSelf: "center",
                width: 40,
                height: 5,
                borderRadius: radius.full,
                backgroundColor: semantic.colors.borderLight,
                marginBottom: spacing.lg,
              }}
            />
            {title ? (
              <Text variant="display" style={{ color: semantic.colors.text, marginBottom: spacing.lg }}>
                {title}
              </Text>
            ) : null}
          </View>
          {children}
        </Animated.View>
      </View>
    </Modal>
  );
}
