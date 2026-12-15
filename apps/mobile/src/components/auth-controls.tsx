import React, { useRef, useState } from "react";
import { Modal, ScrollView, StyleSheet, View, useWindowDimensions } from "react-native";
import { ChevronDown, ChevronUp, Mail } from "lucide-react-native";
import { Field, Pressable, Text, inputTextStyle } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { MEMBERSHIP_PREFIXES, joinMembershipId, splitMembershipId } from "../lib/membership-id";

/** A small joined toggle ("Membership ID | Email"), sized to its labels and
 *  right-aligned, on the dark auth background; the active side is green. */
export function SegmentedTabs<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <View
      accessibilityRole="tablist"
      style={{
        alignSelf: "flex-end",
        flexDirection: "row",
        borderRadius: radius.lg,
        borderWidth: 1,
        borderColor: "rgba(255,255,255,0.18)",
        overflow: "hidden",
      }}
    >
      {options.map((option, i) => {
        const active = option.value === value;
        return (
          <Pressable
            key={option.value}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            onPress={() => onChange(option.value)}
            hitSlop={{ top: 6, bottom: 6 }}
            style={{
              paddingVertical: 6,
              paddingHorizontal: spacing.lg,
              borderLeftWidth: i ? 1 : 0,
              borderLeftColor: "rgba(255,255,255,0.18)",
              backgroundColor: active ? semantic.colors.brand : "transparent",
            }}
          >
            <Text variant="meta" style={{ color: active ? "#fff" : "rgba(255,255,255,0.6)", fontWeight: active ? "600" : "500" }}>
              {option.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** How someone signs in: a Membership ID (letter + number) or email/phone. */
export interface AccountId {
  mode: "membership" | "email";
  prefix: string;
  number: string;
  text: string;
}

/** Starts on whatever was passed in (a Membership ID or an email), else on
 *  Membership ID — most players are club members. */
export function initialAccountId(prefill?: string, fallback: AccountId["mode"] = "membership"): AccountId {
  const split = prefill ? splitMembershipId(prefill) : null;
  if (split) return { mode: "membership", ...split, text: "" };
  return { mode: prefill ? "email" : fallback, prefix: "", number: "", text: prefill ?? "" };
}

/** What the API takes: "E118" or the email/phone as typed. */
export function accountIdValue(id: AccountId): string {
  return id.mode === "membership" ? joinMembershipId(id.prefix, id.number) : id.text.trim();
}

/** The message to show when the identifier is incomplete, else null. */
export function accountIdError(id: AccountId): string | null {
  if (id.mode === "email") return id.text.trim() ? null : "Enter your email or phone number.";
  if (!id.prefix) return "Choose the letter of your Membership ID.";
  return id.number.trim() ? null : "Enter the number of your Membership ID.";
}

const LETTER_ROW = 40;

/** The Membership ID letter: a box that opens a floating list anchored under
 *  it (above it when there's no room below), painted over the screen so the
 *  auth card never clips it. */
function LetterDropdown({ value, onChange }: { value: string; onChange: (prefix: string) => void }) {
  const anchor = useRef<View>(null);
  const [frame, setFrame] = useState<{ x: number; y: number; width: number; height: number } | null>(null);
  const { height: screenHeight } = useWindowDimensions();
  const listHeight = Math.min(MEMBERSHIP_PREFIXES.length * LETTER_ROW, 280);

  const open = () => anchor.current?.measureInWindow((x, y, width, height) => setFrame({ x, y, width, height }));
  const close = () => setFrame(null);
  const below = frame ? frame.y + frame.height + 6 + listHeight < screenHeight - 24 : true;

  return (
    <View ref={anchor} collapsable={false}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: Boolean(frame) }}
        accessibilityLabel={value ? `Membership letter ${value}, change` : "Choose membership letter"}
        onPress={open}
        style={{
          width: 92,
          // Same padding and type as Field so the two sit level.
          paddingVertical: spacing.lg,
          paddingHorizontal: spacing.lgx,
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "space-between",
          borderRadius: radius.xl,
          borderWidth: 1,
          borderColor: frame ? semantic.colors.brand : "rgba(255,255,255,0.2)",
          backgroundColor: "rgba(255,255,255,0.08)",
        }}
      >
        <Text style={[inputTextStyle(14, 600), { color: value ? "#fff" : "rgba(255,255,255,0.45)" }]}>{value || "A–Z"}</Text>
        {frame ? (
          <ChevronUp size={16} strokeWidth={2.4} color="rgba(255,255,255,0.7)" />
        ) : (
          <ChevronDown size={16} strokeWidth={2.4} color="rgba(255,255,255,0.7)" />
        )}
      </Pressable>

      <Modal visible={Boolean(frame)} transparent animationType="fade" onRequestClose={close} statusBarTranslucent>
        <Pressable style={StyleSheet.absoluteFill} onPress={close} accessibilityLabel="Close letter list" />
        {frame ? (
          <View
            style={{
              position: "absolute",
              left: frame.x,
              top: below ? frame.y + frame.height + 6 : frame.y - 6 - listHeight,
              width: Math.max(frame.width, 120),
              height: listHeight,
              borderRadius: radius.lg,
              borderWidth: 1,
              borderColor: "rgba(255,255,255,0.18)",
              backgroundColor: "#151816",
              overflow: "hidden",
              shadowColor: "#000",
              shadowOpacity: 0.45,
              shadowRadius: 18,
              shadowOffset: { width: 0, height: 8 },
              elevation: 12,
            }}
          >
            <ScrollView keyboardShouldPersistTaps="handled">
              {MEMBERSHIP_PREFIXES.map((prefix) => {
                const active = prefix === value;
                return (
                  <Pressable
                    key={prefix}
                    accessibilityRole="menuitem"
                    accessibilityState={{ selected: active }}
                    onPress={() => {
                      onChange(prefix);
                      close();
                    }}
                    style={({ pressed }) => ({
                      height: LETTER_ROW,
                      justifyContent: "center",
                      paddingHorizontal: spacing.lgx,
                      backgroundColor: active ? semantic.colors.brand : pressed ? "rgba(255,255,255,0.08)" : "transparent",
                    })}
                  >
                    <Text style={[inputTextStyle(14, active ? 700 : 500), { color: "#fff" }]}>{prefix}</Text>
                  </Pressable>
                );
              })}
            </ScrollView>
          </View>
        ) : null}
      </Modal>
    </View>
  );
}

/** Membership ID (letter + number) or, unless `membershipOnly`, email/phone,
 *  with the label on the left and the toggle on the right. */
export function AccountIdInput({
  value,
  onChange,
  membershipOnly = false,
}: {
  value: AccountId;
  onChange: (value: AccountId) => void;
  membershipOnly?: boolean;
}) {
  const set = (patch: Partial<AccountId>) => onChange({ ...value, ...patch });
  const mode = membershipOnly ? "membership" : value.mode;

  return (
    <View>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: spacing.smd }}>
        <Text variant="eyebrow" style={{ color: "rgba(255,255,255,0.85)" }}>
          {mode === "membership" ? "Membership ID" : "Email or phone"}
        </Text>
        {membershipOnly ? null : (
          <SegmentedTabs
            options={[
              { value: "membership", label: "Membership ID" },
              { value: "email", label: "Email" },
            ]}
            value={value.mode}
            onChange={(next) => set({ mode: next })}
          />
        )}
      </View>
      {mode === "membership" ? (
        <View style={{ flexDirection: "row", gap: spacing.smd }}>
          <LetterDropdown value={value.prefix} onChange={(prefix) => set({ prefix })} />
          <Field
            value={value.number}
            onChangeText={(number) => set({ number: number.replace(/\D/g, "").slice(0, 5) })}
            keyboardType="number-pad"
            autoComplete="off"
            placeholder="Number, e.g. 118"
            accessibilityLabel="Membership number"
            inverted
            containerStyle={{ flex: 1 }}
          />
        </View>
      ) : (
        <Field
          icon={Mail}
          value={value.text}
          onChangeText={(text) => set({ text })}
          autoCapitalize="none"
          autoCorrect={false}
          autoComplete="username"
          textContentType="username"
          placeholder="you@example.com or phone"
          accessibilityLabel="Email or phone"
          inverted
        />
      )}
    </View>
  );
}
