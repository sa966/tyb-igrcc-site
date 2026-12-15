import React from "react";
import { View } from "react-native";
import { Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { RichBlock, RichDoc, RichInline, RichListItem, RichMark } from "@tyb/schema";
import { safeLink } from "./format";
import { openNewsLink } from "./links";

/**
 * Native renderer for the sanitized rich body (no WebView). Handles exactly
 * the server's allow-list — paragraph, heading 2/3, bullet/ordered lists,
 * blockquote, hard break, bold/italic/link — and silently skips anything
 * else, so a newer server can add node types without crashing older apps.
 */

const BODY_SIZE = 16;
const BODY_LINE = 25;
const MAX_DEPTH = 6;

function hasMark(marks: RichMark[] | undefined, type: RichMark["type"]): RichMark | undefined {
  return marks?.find((m) => m && m.type === type);
}

function Inline({ nodes, size, keyPrefix }: { nodes: RichInline[] | undefined; size: number; keyPrefix: string }) {
  if (!Array.isArray(nodes)) return null;
  return (
    <>
      {nodes.map((node, i) => {
        const key = `${keyPrefix}-${i}`;
        if (!node || typeof node !== "object") return null;
        if (node.type === "hardBreak") return <Text key={key} style={{ fontSize: size }}>{"\n"}</Text>;
        if (node.type !== "text" || typeof node.text !== "string") return null;
        const bold = Boolean(hasMark(node.marks, "bold"));
        const italic = Boolean(hasMark(node.marks, "italic"));
        const link = hasMark(node.marks, "link") as Extract<RichMark, { type: "link" }> | undefined;
        const href = link ? safeLink(link.attrs?.href) : null;
        return (
          <Text
            key={key}
            accessibilityRole={href ? "link" : undefined}
            onPress={href ? () => void openNewsLink(href) : undefined}
            suppressHighlighting={false}
            style={{
              fontSize: size,
              fontWeight: bold ? "700" : undefined,
              fontStyle: italic ? "italic" : undefined,
              color: href ? semantic.colors.brand : undefined,
              textDecorationLine: href ? "underline" : undefined,
            }}
          >
            {node.text}
          </Text>
        );
      })}
    </>
  );
}

function List({ item, ordered, depth, keyPrefix }: { item: Extract<RichBlock, { type: "bulletList" | "orderedList" }>; ordered: boolean; depth: number; keyPrefix: string }) {
  const start = ordered && "attrs" in item && typeof item.attrs?.start === "number" ? item.attrs.start : 1;
  const items = (Array.isArray(item.content) ? item.content : []).filter((li): li is RichListItem => li?.type === "listItem");
  return (
    <View style={{ gap: spacing.sm }}>
      {items.map((li, i) => (
        <View key={`${keyPrefix}-${i}`} style={{ flexDirection: "row", gap: spacing.md }}>
          <Text style={{ fontSize: BODY_SIZE, lineHeight: BODY_LINE, minWidth: ordered ? 22 : 12, color: semantic.colors.accentStrong, fontWeight: "700" }}>
            {ordered ? `${start + i}.` : depth % 2 === 0 ? "•" : "◦"}
          </Text>
          <View style={{ flex: 1, gap: spacing.sm }}>
            <Blocks blocks={li.content} depth={depth + 1} keyPrefix={`${keyPrefix}-${i}`} />
          </View>
        </View>
      ))}
    </View>
  );
}

function Block({ block, depth, keyPrefix }: { block: RichBlock; depth: number; keyPrefix: string }) {
  if (!block || typeof block !== "object" || depth > MAX_DEPTH) return null;
  switch (block.type) {
    case "paragraph":
      if (!block.content?.length) return <View style={{ height: spacing.sm }} />;
      return (
        <Text variant="body" style={{ fontSize: BODY_SIZE, lineHeight: BODY_LINE, color: semantic.colors.text }}>
          <Inline nodes={block.content} size={BODY_SIZE} keyPrefix={keyPrefix} />
        </Text>
      );
    case "heading": {
      const size = block.attrs?.level === 3 ? 17 : 20;
      return (
        <Text variant="heading" accessibilityRole="header" style={{ fontSize: size, color: semantic.colors.text, marginTop: spacing.sm }}>
          <Inline nodes={block.content} size={size} keyPrefix={keyPrefix} />
        </Text>
      );
    }
    case "bulletList":
      return <List item={block} ordered={false} depth={depth} keyPrefix={keyPrefix} />;
    case "orderedList":
      return <List item={block} ordered depth={depth} keyPrefix={keyPrefix} />;
    case "blockquote":
      return (
        <View style={{ borderLeftWidth: 3, borderLeftColor: semantic.colors.accent, backgroundColor: semantic.colors.accentSoft, borderRadius: radius.sm, paddingVertical: spacing.md, paddingHorizontal: spacing.lg, gap: spacing.md }}>
          <Blocks blocks={block.content} depth={depth + 1} keyPrefix={keyPrefix} />
        </View>
      );
    default:
      return null;
  }
}

function Blocks({ blocks, depth, keyPrefix }: { blocks: RichBlock[] | undefined; depth: number; keyPrefix: string }) {
  if (!Array.isArray(blocks)) return null;
  return (
    <>
      {blocks.map((b, i) => (
        <Block key={`${keyPrefix}-${i}`} block={b} depth={depth} keyPrefix={`${keyPrefix}-${i}`} />
      ))}
    </>
  );
}

/** Renders `doc`, or the plain `fallback` text when there's no usable doc. */
export function RichText({ doc, fallback }: { doc?: RichDoc | null; fallback?: string | null }) {
  const blocks = doc && doc.type === "doc" && Array.isArray(doc.content) ? doc.content : null;
  if (blocks && blocks.length > 0) {
    return (
      <View style={{ gap: spacing.lg }}>
        <Blocks blocks={blocks} depth={0} keyPrefix="b" />
      </View>
    );
  }
  if (!fallback) return null;
  return (
    <View style={{ gap: spacing.lg }}>
      {fallback.split(/\n{2,}/).map((para, i) => (
        <Text key={i} variant="body" style={{ fontSize: BODY_SIZE, lineHeight: BODY_LINE, color: semantic.colors.text }}>
          {para}
        </Text>
      ))}
    </View>
  );
}
