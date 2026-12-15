import React, { useCallback, useRef, useState } from "react";
import { FlatList, Image, Modal, ScrollView, StatusBar, useWindowDimensions, View, type NativeScrollEvent, type NativeSyntheticEvent } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { X } from "lucide-react-native";
import { IconButton, Pressable, Text, useReduceMotion } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { ClubNewsImage } from "@tyb/schema";

/** Horizontal strip of gallery thumbnails; tapping one opens the viewer. */
export function GalleryStrip({ images }: { images: ClubNewsImage[] }) {
  const [openAt, setOpenAt] = useState<number | null>(null);
  if (images.length === 0) return null;
  return (
    <View style={{ gap: spacing.md }}>
      <Text variant="label" style={{ fontSize: 15, color: semantic.colors.text }}>
        Photos <Text variant="caption" tone="textMuted">· {images.length}</Text>
      </Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.md, paddingRight: spacing.xl }} style={{ marginRight: -spacing.xl }}>
        {images.map((img, i) => (
          <Pressable
            key={`${img.url}-${i}`}
            accessibilityRole="imagebutton"
            accessibilityLabel={img.caption ? `Photo ${i + 1} of ${images.length}: ${img.caption}` : `Photo ${i + 1} of ${images.length}`}
            onPress={() => setOpenAt(i)}
          >
            <Image
              source={{ uri: img.thumb_url || img.url }}
              accessibilityIgnoresInvertColors
              resizeMode="cover"
              style={{ width: 132, height: 100, borderRadius: radius.lg, backgroundColor: semantic.colors.surfaceMuted }}
            />
          </Pressable>
        ))}
      </ScrollView>
      <GalleryViewer images={images} index={openAt} onClose={() => setOpenAt(null)} />
    </View>
  );
}

/** Full-screen swipeable pager (no pinch-zoom). */
export function GalleryViewer({ images, index, onClose }: { images: ClubNewsImage[]; index: number | null; onClose: () => void }) {
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const reduce = useReduceMotion();
  const [page, setPage] = useState(0);
  const listRef = useRef<FlatList<ClubNewsImage>>(null);
  const visible = index !== null;

  const onShow = useCallback(() => {
    const start = index ?? 0;
    setPage(start);
    listRef.current?.scrollToIndex({ index: start, animated: false });
  }, [index]);

  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const next = Math.round(e.nativeEvent.contentOffset.x / Math.max(width, 1));
    if (next !== page) setPage(next);
  };

  const current = images[page];

  return (
    <Modal visible={visible} transparent={false} animationType={reduce ? "fade" : "slide"} onShow={onShow} onRequestClose={onClose} supportedOrientations={["portrait", "landscape"]}>
      <StatusBar barStyle="light-content" />
      <View style={{ flex: 1, backgroundColor: "#000" }}>
        <FlatList
          ref={listRef}
          data={images}
          horizontal
          pagingEnabled
          showsHorizontalScrollIndicator={false}
          initialScrollIndex={index ?? 0}
          getItemLayout={(_, i) => ({ length: width, offset: width * i, index: i })}
          onScroll={onScroll}
          scrollEventThrottle={32}
          keyExtractor={(img, i) => `${img.url}-${i}`}
          renderItem={({ item, index: i }) => (
            <View style={{ width, height, alignItems: "center", justifyContent: "center" }}>
              <Image
                source={{ uri: item.url }}
                resizeMode="contain"
                accessibilityIgnoresInvertColors
                accessibilityLabel={item.caption ?? `Photo ${i + 1} of ${images.length}`}
                style={{ width, height: height - insets.top - insets.bottom - 120 }}
              />
            </View>
          )}
        />
        <View style={{ position: "absolute", top: insets.top + spacing.md, left: spacing.xl, right: spacing.xl, flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Text variant="meta" style={{ color: semantic.colors.textInverse, fontWeight: "700" }} accessibilityLiveRegion="polite">
            {images.length > 0 ? `${page + 1} / ${images.length}` : ""}
          </Text>
          <IconButton icon={X} label="Close photos" onPress={onClose} background="rgba(255,255,255,0.16)" color={semantic.colors.textInverse} />
        </View>
        {current?.caption ? (
          <View style={{ position: "absolute", left: spacing.xl, right: spacing.xl, bottom: insets.bottom + spacing.xl }}>
            <Text variant="body" style={{ color: semantic.colors.textInverse, textAlign: "center" }}>{current.caption}</Text>
          </View>
        ) : null}
      </View>
    </Modal>
  );
}
