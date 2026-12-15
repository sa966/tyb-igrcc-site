import React, { useMemo, useState } from "react";
import { ScrollView, View } from "react-native";
import { Minus, Plus } from "lucide-react-native";
import { Button, Dialog, dialog, IconButton, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { isoDay } from "./format";

const PRESET_TIMES = ["07:00", "12:00", "18:00", "20:00"];

function nextDays(count: number): { iso: string; date: Date }[] {
  return Array.from({ length: count }, (_, i) => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() + i);
    return { iso: isoDay(d), date: d };
  });
}

function shiftTime(hhmm: string, minutes: number): string {
  const [h, m] = hhmm.split(":").map((x) => Number(x) || 0);
  const total = (((h * 60 + m + minutes) % 1440) + 1440) % 1440;
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

function dayChipLabel(d: Date, i: number): string {
  if (i === 0) return "Today";
  if (i === 1) return "Tomorrow";
  return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric" });
}

function Chip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
      onPress={onPress}
      style={{ borderRadius: radius.full, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brand : semantic.colors.surface, paddingHorizontal: spacing.lg, paddingVertical: spacing.smd }}
    >
      <Text variant="caption" style={{ fontWeight: "700", color: active ? semantic.colors.textInverse : semantic.colors.text }}>{label}</Text>
    </Pressable>
  );
}

/**
 * "Remind me to book": pick when to be reminded and which day you want to
 * play; the backend sends a push then, linking to that day's tee sheet.
 */
export function BookLaterDialog({
  visible,
  onClose,
  defaultTargetDate,
}: {
  visible: boolean;
  onClose: () => void;
  /** Day the golfer is looking at on the Book screen. */
  defaultTargetDate?: string;
}) {
  const days = useMemo(() => nextDays(14), []);
  const [remindDay, setRemindDay] = useState(days[0].iso);
  const [time, setTime] = useState("18:00");
  const [targetDate, setTargetDate] = useState<string>(defaultTargetDate ?? days[1].iso);
  const [busy, setBusy] = useState(false);

  // Keep the target day in step with the Book screen each time it opens.
  const [lastDefault, setLastDefault] = useState(defaultTargetDate);
  if (defaultTargetDate !== lastDefault) {
    setLastDefault(defaultTargetDate);
    if (defaultTargetDate) setTargetDate(defaultTargetDate);
  }

  const [pastError, setPastError] = useState(false);
  const remindAt = new Date(`${remindDay}T${time}:00`);
  const targetBeforeReminder = targetDate < remindDay;

  async function save() {
    if (remindAt.getTime() < Date.now() + 60_000) {
      setPastError(true);
      return;
    }
    setBusy(true);
    try {
      await client().createBookingReminder({ remind_at: remindAt.toISOString(), target_date: targetDate });
      onClose();
      const when = remindAt.toLocaleString("en-GB", { weekday: "long", hour: "2-digit", minute: "2-digit" });
      dialog.alert("Reminder set", `We'll remind you ${when} to book your round.`, undefined, { tone: "success" });
    } catch (e) {
      dialog.alert("Couldn't set the reminder", describeError(e), undefined, { tone: "danger" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog visible={visible} onDismiss={onClose} accessibilityLabel="Remind me to book">
      <Text variant="heading" accessibilityRole="header" style={{ color: semantic.colors.text }}>Remind me to book</Text>
      <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.xs }}>{"We'll send a push with a link straight to the tee sheet."}</Text>

      <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.lgx, marginBottom: spacing.smd, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.6 }}>Remind me on</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.smd }}>
        {days.map((d, i) => (
          <Chip key={d.iso} label={dayChipLabel(d.date, i)} active={remindDay === d.iso} onPress={() => { setRemindDay(d.iso); setPastError(false); }} />
        ))}
      </ScrollView>

      <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.lgx, marginBottom: spacing.smd, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.6 }}>At</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: spacing.smd }}>
        {PRESET_TIMES.map((t) => (
          <Chip key={t} label={t} active={time === t} onPress={() => { setTime(t); setPastError(false); }} />
        ))}
      </View>
      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.lgx, marginTop: spacing.mdg }}>
        <IconButton icon={Minus} label="15 minutes earlier" onPress={() => { setTime((t) => shiftTime(t, -15)); setPastError(false); }} />
        <Text font="display" style={{ minWidth: 64, textAlign: "center", fontSize: 20, fontWeight: "800", color: semantic.colors.text }}>{time}</Text>
        <IconButton icon={Plus} label="15 minutes later" onPress={() => { setTime((t) => shiftTime(t, 15)); setPastError(false); }} />
      </View>

      <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.lgx, marginBottom: spacing.smd, fontWeight: "700", textTransform: "uppercase", letterSpacing: 0.6 }}>To book for</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: spacing.smd }}>
        {days.map((d, i) => (
          <Chip key={d.iso} label={dayChipLabel(d.date, i)} active={targetDate === d.iso} onPress={() => setTargetDate(d.iso)} />
        ))}
      </ScrollView>

      {pastError || targetBeforeReminder ? (
        <Text variant="caption" tone="danger" style={{ marginTop: spacing.mdg }}>
          {pastError ? "Pick a time that's still ahead." : "The day to book can't be before the reminder."}
        </Text>
      ) : null}

      <View style={{ flexDirection: "row", gap: spacing.mdg, marginTop: spacing.xl }}>
        <Button label="Cancel" tone="ghost" size="md" style={{ flex: 1 }} onPress={onClose} />
        <Button label="Set reminder" size="md" style={{ flex: 1 }} loading={busy} disabled={targetBeforeReminder} onPress={() => void save()} />
      </View>
    </Dialog>
  );
}
