import { errorText } from "../../lib/errors";
import React, { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { router, useLocalSearchParams } from "expo-router";
import { ArrowLeft, Check, Plus, Search, Tag, UserPlus } from "lucide-react-native";
import { Avatar, BottomAction, Button, dialog, Field, HandicapBadge, IconButton, Pressable, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { BookingPlayer, Account, RoundWithScores, ScoreEntryMode } from "@tyb/schema";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { getActiveRound, markPlayerWithdrawn, mergeBackendRoundIntoActive, patchActiveRound, setActiveRound, sliceHolesFor } from "../../features/round/store";
import type { RoundHoleMeta } from "../../features/round/store";
import { gradeFor } from "../../lib/grade-for";
import { formatTeeTime } from "../../lib/club-time";
import { holeTypeLabel, roundTypeLabel, scoringFormatLabel } from "../../lib/labels";
import { dateLabel } from "../../features/player/home-data";

const HOLE_OPTIONS: { id: string; label: string; detail: string }[] = [
  { id: "full_18", label: "Full 18", detail: "Holes 1–18" },
  { id: "front_9", label: "Front 9", detail: "Holes 1–9" },
  { id: "back_9", label: "Back 9", detail: "Holes 10–18" },
];

const ENTRY_MODES: { id: ScoreEntryMode; label: string; detail: string }[] = [
  { id: "anyone", label: "Anyone on the round", detail: "Every player enters their own and others' scores" },
  { id: "self_only", label: "Each player only their own", detail: "You can only enter your own score" },
  { id: "scattered", label: "Scattered scoring", detail: "Everyone records everyone else — never yourself" },
];


export default function RoundSettingsScreen() {
  const { roundId } = useLocalSearchParams<{ roundId: string }>();
  const { profile } = useAuth();
  const [round, setRound] = useState<RoundWithScores | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [holeType, setHoleType] = useState<string | null>(null);
  const [startingHole, setStartingHole] = useState<number | null>(null);
  const [netScoring, setNetScoring] = useState<boolean | null>(null);
  const [scoreEntryMode, setScoreEntryMode] = useState<ScoreEntryMode | null>(null);
  const [roundName, setRoundName] = useState<string | null>(null);

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const [showAddPlayer, setShowAddPlayer] = useState(false);
  const [memberQuery, setMemberQuery] = useState("");
  const [memberSuggestions, setMemberSuggestions] = useState<Account[]>([]);
  const [memberResults, setMemberResults] = useState<Account[]>([]);
  const [addingId, setAddingId] = useState<string | null>(null);
  // Rounds on a booking can only hold the booking's players: offer those
  // not on the round yet (e.g. someone removed by mistake) instead of a search.
  const [bookingPlayers, setBookingPlayers] = useState<BookingPlayer[] | null>(null);
  const bookingId = round?.tee_time_booking_id ?? null;
  useEffect(() => {
    if (!bookingId) return;
    let cancelled = false;
    client()
      .getBookingPlayers(bookingId)
      .then((list) => !cancelled && setBookingPlayers(list))
      .catch(() => !cancelled && setBookingPlayers([]));
    return () => { cancelled = true; };
  }, [bookingId]);

  const load = useCallback(() => {
    if (!roundId) return;
    setLoading(true);
    setError(null);
    return client()
      .getRoundWithScores(roundId)
      .then((data) => {
        // Live scoring reads the in-memory round: pick up players added here.
        const merged = mergeBackendRoundIntoActive(data as unknown as Record<string, unknown>);
        if (merged) setActiveRound(merged);
        setRound(data);
        const settings = (data.round_settings ?? data.settings ?? {}) as Record<string, unknown>;
        setHoleType(data.hole_type ?? "full_18");
        setStartingHole(data.starting_hole ?? 1);
        setNetScoring(settings.net_scoring === true);
        setScoreEntryMode((settings.score_entry_mode as ScoreEntryMode) ?? "anyone");
        setRoundName(data.name ?? "");
      })
      .catch((e) => setError(errorText(e, "We couldn't load this round.")))
      .finally(() => setLoading(false));
  }, [roundId]);

  useEffect(() => {
    const t = setTimeout(load, 0);
    return () => clearTimeout(t);
  }, [load]);

  useEffect(() => {
    const t = setTimeout(() => {
      if (memberQuery.trim().length >= 2) {
        setMemberResults([]);
        return;
      }
      client()
        .listMembers(1, 4)
        .then(setMemberSuggestions)
        .catch(() => setMemberSuggestions([]));
    }, 0);
    return () => clearTimeout(t);
  }, [memberQuery]);

  useEffect(() => {
    if (memberQuery.trim().length < 2) return;
    const t = setTimeout(() => {
      client()
        .searchAccounts(memberQuery.trim())
        .then((res) => setMemberResults(res.data))
        .catch(() => setMemberResults([]));
    }, 350);
    return () => clearTimeout(t);
  }, [memberQuery]);

  async function addMember(accountId: string) {
    if (!roundId || addingId) return;
    setAddingId(accountId);
    try {
      await client().addRoundParticipant(roundId, accountId);
      await load();
      setMemberQuery("");
      setMemberResults([]);
      setShowAddPlayer(false);
    } catch (e) {
      dialog.alert("Couldn't add player", errorText(e, "Please try again."));
    } finally {
      setAddingId(null);
    }
  }

  async function removePlayer(accountId: string, name: string) {
    if (!roundId) return;
    const active = round?.participants.filter((p) => p.status !== "withdrawn") ?? [];
    if (active.length <= 1) {
      dialog.alert("Can't remove", "At least one player needs to stay active in the round.");
      return;
    }
    dialog.alert(`Remove ${name}?`, "They'll keep any scores already entered, but won't be required for the rest of the round.", [
      { text: "Cancel", style: "cancel" },
      {
        text: "Remove",
        style: "destructive",
        onPress: () => {
          client()
            .withdrawParticipant(roundId, accountId)
            .then(() => {
              // Live scoring reads the in-memory round: stop asking for (and
              // sending) this player's scores straight away.
              if (getActiveRound()?.id === roundId) markPlayerWithdrawn(accountId);
              return load();
            })
            .catch((e) => dialog.alert("Couldn't remove player", errorText(e, "Please try again.")));
        },
      },
    ]);
  }

  async function save() {
    if (!roundId) return;
    setSaving(true);
    setSaveError(null);
    setSaved(false);
    const settings: Record<string, unknown> = {};
    const fields: Record<string, unknown> = {};
    if (netScoring != null) settings.net_scoring = netScoring;
    if (scoreEntryMode != null) settings.score_entry_mode = scoreEntryMode;
    const holesChanged = holeType != null && holeType !== round?.hole_type;
    if (holesChanged) fields.hole_type = holeType;
    if (startingHole != null && startingHole !== round?.starting_hole) fields.starting_hole = startingHole;
    const name = roundName?.trim();
    if (name && name !== round?.name) fields.name = name;
    try {
      await client().updateRound(roundId, settings, fields);
      setSaved(true);
      // Push every changed setting into the live store so live-scoring
      // reflects it the moment we navigate back — no reopen required. The
      // store's in-memory hole meta is fetched fresh (not sliced from the
      // current 9-hole array) so a Back 9 → 18 holes switch can grow back
      // to the full set too.
      const active = getActiveRound();
      if (active && active.id === roundId) {
        let newHoles: RoundHoleMeta[] | undefined;
        if (holesChanged) {
          try {
            const scorecard = await client().getRoundScorecard(roundId);
            newHoles = sliceHolesFor(
              (scorecard.holes ?? []).map((h) => ({
                par: h.par ?? null,
                yards: h.metres_gents != null ? Math.round(h.metres_gents * 1.0936133) : null,
              })),
              holeType ?? undefined,
            );
          } catch {
            // Scorecard unavailable — keep the current hole set rather than
            // leave the round in a mixed state (stale holes, new hole count).
          }
        }
        patchActiveRound({
          ...(name ? { name } : {}),
          ...(scoreEntryMode != null ? { scoreEntryMode } : {}),
          // An edited hole set restarts at hole 1 of the new set.
          ...(newHoles ? { holes: newHoles, hole: 1 } : {}),
        });
      }
      // "Save and open the game immediately": this screen is only ever
      // pushed from live-scoring, so going back lands right back in it.
      router.back();
    } catch (e) {
      setSaveError(errorText(e, "We couldn't save those changes. Please try again."));
    } finally {
      setSaving(false);
    }
  }

  const participants = round?.participants ?? [];
  const activePlayers = participants.filter((p) => p.status !== "withdrawn");
  const participantIds = new Set(participants.map((p) => p.account_id));

  return (
    <Screen
      statusBar="dark"
      footer={
        <BottomAction hint={saved ? "Saved" : saveError ?? undefined}>
          <Button
            label="Save changes"
            loading={saving}
            disabled={saving || !round}
            onPress={() => void save()}
            hitSlop={{ top: 10, bottom: 8, left: 16, right: 16 }}
          />
        </BottomAction>
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <IconButton
            icon={ArrowLeft}
            label="Back"
            onPress={() => router.back()}
            background={semantic.colors.surface}
            style={{ borderWidth: 1, borderColor: semantic.colors.borderLight }}
          />
          <Text variant="label" style={{ color: semantic.colors.text }}>Round settings</Text>
          <View style={{ width: 36 }} />
        </View>
      </View>

      {loading ? (
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
          <ActivityIndicator />
        </View>
      ) : error || !round ? (
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center", padding: spacing.xl }}>
          <Text variant="body" tone="textMuted" style={{ textAlign: "center" }}>
            {error ?? "This round isn't available."}
          </Text>
          <View style={{ marginTop: spacing.xl }}>
            <Button label="Go back" tone="outline" onPress={() => router.back()} />
          </View>
        </View>
      ) : (
        <View style={{ paddingHorizontal: spacing.xl, paddingBottom: spacing.xl }}>
          {/* Round name */}
          <View style={{ marginTop: spacing.xl5 }}>
            <Field
              icon={Tag}
              label="Round name"
              placeholder="e.g. Saturday morning fourball"
              value={roundName ?? ""}
              onChangeText={setRoundName}
              maxLength={60}
            />
          </View>

          {/* Round summary */}
          <View style={{ marginTop: spacing.xl5, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
            <Text variant="label" style={{ color: semantic.colors.text }}>{round.name}</Text>
            <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.xs }}>
              {roundTypeLabel(round.type)}
              {round.scoring_format ? ` · ${scoringFormatLabel(round.scoring_format)}` : ""}
              {round.start_date ? ` · ${dateLabel(round.start_date)}` : ""}
              {formatTeeTime(round.start_time) ? ` at ${formatTeeTime(round.start_time)}` : ""}
            </Text>
            <Text variant="caption" tone="textMuted" style={{ marginTop: spacing.xs }}>
              {holeTypeLabel(round.hole_type, round.hole_count)} · {activePlayers.length} player{activePlayers.length === 1 ? "" : "s"}
            </Text>
          </View>

          {/* Players */}
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700", marginTop: spacing.xl5, marginBottom: spacing.mdg }}>
            Players
          </Text>
          <View style={{ gap: spacing.mdg }}>
            {participants.map((p) => {
              const withdrawn = p.status === "withdrawn";
              const isSelf = profile?.id === p.account_id;
              return (
                <View key={p.account_id} style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg, opacity: withdrawn ? 0.55 : 1 }}>
                  <Avatar name={p.name || "Player"} source={p.avatar_url || p.profile_image_url} size={36} />
                  <View style={{ flex: 1 }}>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>
                      {p.name || "Player"}
                      {isSelf ? " (You)" : ""}
                      {withdrawn ? " — removed" : p.status === "invited" ? " · invited" : ""}
                    </Text>
                    <Text variant="caption" tone="textMuted">
                      HCP {p.handicap != null ? p.handicap : "—"}
                      {p.playing_hcp != null ? ` · playing ${p.playing_hcp}` : ""}
                      {p.tee_box_name ? ` · ${p.tee_box_name}` : ""}
                    </Text>
                  </View>
                  {!withdrawn && !isSelf ? (
                    <IconButton
                      icon={({ size, color }) => (
                        <Text style={{ fontSize: size ?? 16, fontWeight: "900", color, lineHeight: 18 }}>×</Text>
                      )}
                      label={`Remove ${p.name || "player"}`}
                      onPress={() => removePlayer(p.account_id, p.name || "Player")}
                      background={semantic.colors.dangerSoft}
                      color={semantic.colors.danger}
                    />
                  ) : null}
                </View>
              );
            })}
          </View>
          <View style={{ marginTop: spacing.mdg, gap: spacing.mdg }}>
            {bookingId ? (
              (() => {
                const missing = (bookingPlayers ?? []).filter((bp) => bp.account_id && !participantIds.has(bp.account_id));
                return missing.length > 0 ? (
                  <View style={{ gap: spacing.smd }}>
                    <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700" }}>
                      On your booking, not in the round
                    </Text>
                    {missing.map((bp) => {
                      const name = [bp.first_name, bp.last_name].filter(Boolean).join(" ") || "Member";
                      return (
                        <Button
                          key={bp.id}
                          tone="outline"
                          icon={UserPlus}
                          label={addingId === bp.account_id ? "Adding…" : `Add ${name}`}
                          disabled={Boolean(addingId)}
                          onPress={() => void addMember(bp.account_id as string)}
                        />
                      );
                    })}
                  </View>
                ) : (
                  <Text variant="caption" tone="textMuted">Everyone on your booking is in this round.</Text>
                );
              })()
            ) : (
              <>
              <Button
                label={showAddPlayer ? "Close player search" : "Add a player"}
                tone="outline"
                icon={UserPlus}
                onPress={() => setShowAddPlayer((s) => !s)}
              />

              {showAddPlayer ? (
                <View style={{ gap: spacing.mdg }}>
                  <Field icon={Search} label="Search members" placeholder="Name, username or Membership ID" value={memberQuery} onChangeText={setMemberQuery} autoCapitalize="none" />

                  {memberQuery.trim().length < 2 && memberSuggestions.length > 0 ? (
                    <View style={{ gap: spacing.smd }}>
                      <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700" }}>
                        Suggested members
                      </Text>
                      {memberSuggestions.map((a) => (
                        <MemberRow key={a.id} account={a} participantIds={participantIds} addingId={addingId} onAdd={addMember} />
                      ))}
                    </View>
                  ) : null}

                  {memberResults.length > 0 ? (
                    <View style={{ gap: spacing.smd }}>
                      {memberResults.slice(0, 4).map((a) => (
                        <MemberRow key={a.id} account={a} participantIds={participantIds} addingId={addingId} onAdd={addMember} />
                      ))}
                    </View>
                  ) : null}
                </View>
              ) : null}
              </>
            )}

            <Button
              label="Invite a guest"
              tone="outline"
              icon={UserPlus}
              onPress={() =>
                router.push({
                  pathname: "/player/invite-guest",
                  params: { roundId: round.id, roundName: round.name },
                })
              }
            />
          </View>

          {/* Hole count */}
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700", marginTop: spacing.xl5, marginBottom: spacing.mdg }}>
            Holes
          </Text>
          <View style={{ flexDirection: "row", gap: spacing.smd }}>
            {HOLE_OPTIONS.map((h) => {
              const active = holeType === h.id;
              return (
                <PressableRow key={h.id} active={active} label={h.label} sub={h.detail} onPress={() => setHoleType(h.id)} />
              );
            })}
          </View>

          {/* Scoring */}
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700", marginTop: spacing.xl5, marginBottom: spacing.mdg }}>
            Scoring
          </Text>
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
            <Pressable
              accessibilityRole="button"
              onPress={() => setNetScoring(!netScoring)}
              style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}
            >
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Net scoring</Text>
                <Text variant="caption" tone="textMuted">Handicap allowance applies to scores</Text>
              </View>
              <View style={{ width: 52, height: 30, borderRadius: radius.full, backgroundColor: netScoring ? semantic.colors.brand : semantic.colors.borderLight, alignItems: "center", justifyContent: "center", paddingHorizontal: spacing.xs }}>
                <View style={{ alignSelf: netScoring ? "flex-end" : "flex-start", width: 24, height: 24, borderRadius: radius.full, backgroundColor: "#fff", shadowColor: "#000", shadowOffset: { width: 0, height: 1 }, shadowOpacity: 0.2, shadowRadius: 2, elevation: 2 }} />
              </View>
            </Pressable>
          </View>

          {/* Score entry mode */}
          <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.4, fontWeight: "700", marginTop: spacing.xl5, marginBottom: spacing.mdg }}>
            Score entry
          </Text>
          <View style={{ gap: spacing.mdg }}>
            {ENTRY_MODES.map((m) => {
              const active = scoreEntryMode === m.id;
              return (
                <Pressable
                  key={m.id}
                  accessibilityRole="button"
                  onPress={() => setScoreEntryMode(m.id)}
                  style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}
                >
                  <View style={{ width: 16, height: 16, borderRadius: radius.full, borderWidth: active ? 5 : 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: semantic.colors.surface }} />
                  <View style={{ flex: 1 }}>
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{m.label}</Text>
                    <Text variant="caption" tone="textMuted">{m.detail}</Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
      )}
    </Screen>
  );
}

function PressableRow({ active, label, sub, onPress }: { active: boolean; label: string; sub: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
      onPress={onPress}
      style={{ flex: 1, alignItems: "center", gap: spacing.xs, borderRadius: radius.lg, borderWidth: 1, borderColor: active ? semantic.colors.brand : semantic.colors.borderLight, backgroundColor: active ? semantic.colors.brandSoft : semantic.colors.surface, paddingVertical: spacing.mdg }}
    >
      <Text variant="body" style={{ fontWeight: "700", color: active ? semantic.colors.brand : semantic.colors.text }}>{label}</Text>
      <Text variant="meta" tone="textMuted">{sub}</Text>
    </Pressable>
  );
}

function MemberRow({ account, participantIds, addingId, onAdd }: { account: Account; participantIds: Set<string>; addingId: string | null; onAdd: (accountId: string) => void }) {
  const added = participantIds.has(account.id);
  const adding = addingId === account.id;
  const name = [account.first_name, account.last_name].filter(Boolean).join(" ") || account.username || "Member";
  const busy = adding || addingId !== null;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx, borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg }}>
      <Avatar name={name} source={account.avatar_url} size={36} />
      <View style={{ flex: 1 }}>
        <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>{name}</Text>
        <Text variant="caption" tone="textMuted">
          {account.is_guest
            ? "Guest"
            : account.membership_number
              ? `Member ${account.membership_number}`
              : account.username
                ? `Member · @${account.username}`
                : "Member"}
          {account.handicap != null ? ` · ${account.handicap.toFixed(1)} hcp` : ""}
        </Text>
      </View>
      {!added && account.handicap != null ? <HandicapBadge grade={gradeFor(account.handicap)} index={account.handicap} /> : null}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={added ? "Already in this round" : `Add ${name}`}
        disabled={added || busy}
        onPress={() => onAdd(account.id)}
        style={{ width: 32, height: 32, borderRadius: radius.full, backgroundColor: added ? semantic.colors.surfaceMuted : semantic.colors.brand, alignItems: "center", justifyContent: "center" }}
      >
        {added ? <Check size={16} strokeWidth={2.6} color={semantic.colors.textMuted} /> : <Plus size={16} strokeWidth={2.6} color={adding ? "transparent" : semantic.colors.textInverse} />}
      </Pressable>
      {adding ? <ActivityIndicator size="small" color={semantic.colors.brand} /> : null}
    </View>
  );
}