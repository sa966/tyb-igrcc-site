import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { router } from "expo-router";
import * as ImagePicker from "expo-image-picker";
import { AtSign, Camera, Check, ChevronLeft, Clock, Mail, Send, User } from "lucide-react-native";
import { Avatar, BottomAction, Button, dialog, Field, HandicapBadge, Pressable, Screen, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { HandicapChangeRequest, ProfileUpdate } from "@tyb/schema";
import { useAuth } from "../../lib/auth-context";
import { client } from "../../lib/client";
import { describeError } from "../../lib/errors";
import { gradeFor } from "../../lib/grade-for";
import { GENDER_OPTIONS, profileGender, type Gender } from "../../lib/gender";

const USERNAME_RE = /^[a-z0-9._]{3,30}$/;

function usernameHint(value: string): string | null {
  if (!value) return "Pick a username so other players can find you.";
  if (value.length < 3) return "At least 3 characters.";
  if (value.length > 30) return "30 characters at most.";
  if (!USERNAME_RE.test(value)) return "Lowercase letters, numbers, dots and underscores only.";
  return null;
}

function SectionLabel({ children }: { children: string }) {
  return (
    <Text variant="caption" tone="textMuted" style={{ textTransform: "uppercase", letterSpacing: 1.2, fontWeight: "700" }}>
      {children}
    </Text>
  );
}

/**
 * Edit your own profile: photo, name, username. Handicap index isn't
 * edited here directly — it's a request staff approve (keeps competition
 * handicaps trustworthy), with its status shown inline.
 */
export default function ProfileEditScreen() {
  const { profile, refreshProfile } = useAuth();

  const [firstName, setFirstName] = useState(profile?.first_name ?? "");
  const [lastName, setLastName] = useState(profile?.last_name ?? "");
  const [username, setUsername] = useState(profile?.username ?? "");
  const savedGender = profileGender(profile);
  const [gender, setGender] = useState<Gender | null>(savedGender);
  const [saving, setSaving] = useState(false);
  const [fieldError, setFieldError] = useState<{ field: "username" | "form"; message: string } | null>(null);

  const [avatarUri, setAvatarUri] = useState<string | undefined>(profile?.avatar_url);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);

  const [requests, setRequests] = useState<HandicapChangeRequest[] | null>(null);
  const [requestOpen, setRequestOpen] = useState(false);
  const [requested, setRequested] = useState("");
  const [reason, setReason] = useState("");
  const [requesting, setRequesting] = useState(false);

  const loadRequests = useCallback(() => {
    client()
      .getMyHandicapRequests()
      .then((list) => setRequests(Array.isArray(list) ? list : []))
      .catch(() => setRequests([]));
  }, []);
  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const pending = requests?.find((r) => r.status === "pending") ?? null;
  const lastReviewed = requests?.find((r) => r.status !== "pending") ?? null;

  const normalizedUsername = username.trim().toLowerCase().replace(/^@/, "");
  const usernameProblem = usernameHint(normalizedUsername);
  const dirty = useMemo(
    () =>
      firstName.trim() !== (profile?.first_name ?? "") ||
      lastName.trim() !== (profile?.last_name ?? "") ||
      normalizedUsername !== (profile?.username ?? "") ||
      gender !== savedGender,
    [firstName, lastName, normalizedUsername, gender, savedGender, profile],
  );
  const canSave = dirty && !saving && firstName.trim().length > 0 && lastName.trim().length > 0 && !usernameProblem;

  async function save() {
    if (!canSave) return;
    setSaving(true);
    setFieldError(null);
    const patch: ProfileUpdate & { gender?: Gender } = {};
    if (firstName.trim() !== (profile?.first_name ?? "")) patch.first_name = firstName.trim();
    if (lastName.trim() !== (profile?.last_name ?? "")) patch.last_name = lastName.trim();
    if (normalizedUsername !== (profile?.username ?? "")) patch.username = normalizedUsername;
    if (gender && gender !== savedGender) patch.gender = gender;
    try {
      await client().updateProfile(patch);
      await refreshProfile();
      dialog.alert("Profile updated", "Your changes are saved.", [{ text: "Done", onPress: () => router.back() }], {
        tone: "success",
      });
    } catch (e) {
      const status = (e as { response?: { status?: number } })?.response?.status;
      const message = describeError(e);
      if (status === 409) setFieldError({ field: "username", message });
      else setFieldError({ field: "form", message });
    } finally {
      setSaving(false);
    }
  }

  async function pickPhoto(source: "library" | "camera") {
    const permission =
      source === "camera"
        ? await ImagePicker.requestCameraPermissionsAsync()
        : await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) {
      dialog.alert(
        source === "camera" ? "Camera access is off" : "Photo access is off",
        `Allow TYB Golf to use your ${source === "camera" ? "camera" : "photos"} in Settings to change your profile photo.`,
        [{ text: "OK" }],
        { tone: "warning" },
      );
      return;
    }
    const options: ImagePicker.ImagePickerOptions = {
      mediaTypes: ["images"],
      allowsEditing: true,
      aspect: [1, 1],
      quality: 0.8,
    };
    const result =
      source === "camera"
        ? await ImagePicker.launchCameraAsync(options)
        : await ImagePicker.launchImageLibraryAsync(options);
    if (result.canceled || !result.assets?.[0]) return;
    const asset = result.assets[0];
    if (asset.fileSize && asset.fileSize > 5 * 1024 * 1024) {
      dialog.alert("Photo too large", "Choose a photo under 5MB.", [{ text: "OK" }], { tone: "warning" });
      return;
    }
    const previous = avatarUri;
    setAvatarUri(asset.uri);
    setUploadProgress(0);
    try {
      const mime = asset.mimeType ?? "image/jpeg";
      const ext = mime.split("/")[1] ?? "jpg";
      await client().uploadAvatar(
        { uri: asset.uri, name: asset.fileName ?? `avatar.${ext}`, type: mime },
        (f) => setUploadProgress(f),
      );
      await refreshProfile();
    } catch (e) {
      setAvatarUri(previous);
      dialog.alert("Couldn't update photo", describeError(e), [{ text: "OK" }], { tone: "danger" });
    } finally {
      setUploadProgress(null);
    }
  }

  function changePhoto() {
    dialog.alert("Profile photo", undefined, [
      { text: "Cancel", style: "cancel" },
      { text: "Take photo", onPress: () => void pickPhoto("camera") },
      { text: "Choose from library", onPress: () => void pickPhoto("library") },
    ]);
  }

  const requestedValue = Number(requested.replace(",", "."));
  const requestValid =
    requested.trim() !== "" && Number.isFinite(requestedValue) && requestedValue >= -10 && requestedValue <= 54;

  async function submitHandicapRequest() {
    if (!requestValid || requesting) return;
    setRequesting(true);
    try {
      await client().requestHandicapChange(Math.round(requestedValue * 10) / 10, reason.trim() || undefined);
      setRequestOpen(false);
      setRequested("");
      setReason("");
      loadRequests();
      dialog.alert(
        "Request sent",
        "Club staff will review your new handicap index. We'll notify you when it's decided.",
        [{ text: "OK" }],
        { tone: "success" },
      );
    } catch (e) {
      dialog.alert("Couldn't send request", describeError(e), [{ text: "OK" }], { tone: "danger" });
    } finally {
      setRequesting(false);
    }
  }

  const name = [firstName.trim(), lastName.trim()].filter(Boolean).join(" ") || "Golfer";
  const uploading = uploadProgress != null;

  return (
    <Screen
      footer={
        <BottomAction hint={dirty ? undefined : "Make a change to save."}>
          <Button label="Save changes" icon={Check} loading={saving} disabled={!canSave} onPress={() => void save()} />
        </BottomAction>
      }
    >
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Back"
            onPress={() => router.back()}
            style={{ width: 36, height: 36, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}
          >
            <ChevronLeft size={16} strokeWidth={2.8} color={semantic.colors.text} />
          </Pressable>
          <Text variant="label" style={{ color: semantic.colors.text }}>Edit profile</Text>
          <View style={{ width: 36 }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl5, paddingBottom: spacing.xl5, gap: spacing.xl5 }}>
        <View style={{ alignItems: "center", gap: spacing.mdg }}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Change profile photo"
            disabled={uploading}
            onPress={changePhoto}
            style={{ alignItems: "center" }}
          >
            <View>
              <Avatar name={name} source={avatarUri} size={96} ringColor={semantic.colors.accent} ringWidth={3} />
              {uploading ? (
                <View style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 0, borderRadius: radius.full, backgroundColor: "rgba(0,0,0,0.45)", alignItems: "center", justifyContent: "center" }}>
                  <ActivityIndicator color={semantic.colors.textInverse} />
                  <Text variant="caption" style={{ color: semantic.colors.textInverse, fontWeight: "700", marginTop: 2 }}>
                    {Math.round((uploadProgress ?? 0) * 100)}%
                  </Text>
                </View>
              ) : null}
              <View style={{ position: "absolute", right: 0, bottom: 0, width: 32, height: 32, borderRadius: radius.full, backgroundColor: semantic.colors.brand, borderWidth: 2, borderColor: semantic.colors.background, alignItems: "center", justifyContent: "center" }}>
                <Camera size={15} strokeWidth={2.6} color={semantic.colors.textInverse} />
              </View>
            </View>
          </Pressable>
          <Text variant="caption" tone="textMuted">{uploading ? "Uploading photo…" : "Tap to change photo"}</Text>
        </View>

        <View style={{ gap: spacing.lgx }}>
          <SectionLabel>About you</SectionLabel>
          <Field icon={User} label="First name" value={firstName} onChangeText={setFirstName} autoCapitalize="words" maxLength={50} textContentType="givenName" />
          <Field icon={User} label="Last name" value={lastName} onChangeText={setLastName} autoCapitalize="words" maxLength={50} textContentType="familyName" />
          <Field
            icon={AtSign}
            label="Username"
            value={username}
            onChangeText={(v) => {
              setUsername(v);
              if (fieldError?.field === "username") setFieldError(null);
            }}
            autoCapitalize="none"
            autoCorrect={false}
            maxLength={31}
            error={fieldError?.field === "username" ? fieldError.message : normalizedUsername !== (profile?.username ?? "") ? usernameProblem : null}
          />
          <View style={{ gap: spacing.smd }}>
            <Text variant="caption" tone="textMuted" style={{ fontWeight: "600" }}>Gender</Text>
            <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: spacing.xs, borderRadius: radius.xl, backgroundColor: semantic.colors.surfaceMuted, padding: spacing.xs }}>
              {GENDER_OPTIONS.map((o) => {
                const active = gender === o.value;
                return (
                  <Pressable
                    key={o.value}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: active }}
                    onPress={() => setGender(o.value)}
                    style={{ flex: 1, alignItems: "center", borderRadius: radius.lg, paddingVertical: spacing.mdg, backgroundColor: active ? semantic.colors.surface : "transparent" }}
                  >
                    <Text variant="meta" style={{ fontWeight: "700", color: active ? semantic.colors.text : semantic.colors.textMuted }}>{o.label}</Text>
                  </Pressable>
                );
              })}
            </View>
            <Text variant="caption" tone="textMuted">
              {gender ? "Used for women-only tee times like Thursday Ladies' morning." : "Not set — needed to book Thursday Ladies' morning."}
            </Text>
          </View>
          <Field icon={Mail} label="Email" value={profile?.email ?? ""} editable={false} />
          <Text variant="caption" tone="textMuted">To change your email, contact the club.</Text>
          {fieldError?.field === "form" ? (
            <Text variant="caption" tone="danger">{fieldError.message}</Text>
          ) : null}
        </View>

        <View style={{ gap: spacing.lgx }}>
          <SectionLabel>Handicap</SectionLabel>
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx, gap: spacing.lgx }}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.lgx }}>
              <View style={{ flex: 1 }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text }}>Handicap index</Text>
                <Text variant="caption" tone="textMuted">Changes are approved by club staff.</Text>
              </View>
              {profile?.handicap != null ? (
                <HandicapBadge grade={gradeFor(profile.handicap)} index={profile.handicap} />
              ) : (
                <Text variant="body" tone="textMuted">Not set</Text>
              )}
            </View>

            {requests === null ? (
              <ActivityIndicator color={semantic.colors.brand} />
            ) : pending ? (
              <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.mdg, borderRadius: radius.lg, backgroundColor: semantic.colors.accentSoft, padding: spacing.mdg }}>
                <Clock size={16} strokeWidth={2.4} color={semantic.colors.accentStrong} />
                <Text variant="caption" style={{ flex: 1, color: semantic.colors.accentStrong, fontWeight: "600" }}>
                  Change to {pending.requested_handicap.toFixed(1)} is waiting for review.
                </Text>
              </View>
            ) : requestOpen ? (
              <View style={{ gap: spacing.lgx }}>
                <Field
                  label="New handicap index"
                  placeholder="e.g. 12.4"
                  value={requested}
                  onChangeText={setRequested}
                  keyboardType="decimal-pad"
                  maxLength={5}
                  error={requested.trim() !== "" && !requestValid ? "Enter a number between -10 and 54." : null}
                />
                <Field
                  label="Reason (optional)"
                  placeholder="e.g. Updated after 20 qualifying rounds"
                  value={reason}
                  onChangeText={setReason}
                  maxLength={500}
                  multiline
                />
                <View style={{ flexDirection: "row", gap: spacing.mdg }}>
                  <Button tone="ghost" size="md" label="Cancel" style={{ flex: 1 }} onPress={() => setRequestOpen(false)} />
                  <Button size="md" label="Send request" icon={Send} loading={requesting} disabled={!requestValid} style={{ flex: 1 }} onPress={() => void submitHandicapRequest()} />
                </View>
              </View>
            ) : (
              <>
                {lastReviewed ? (
                  <Text variant="caption" tone={lastReviewed.status === "approved" ? "brand" : "danger"}>
                    Last request ({lastReviewed.requested_handicap.toFixed(1)}) was {lastReviewed.status}
                    {lastReviewed.review_note ? `: ${lastReviewed.review_note}` : "."}
                  </Text>
                ) : null}
                <Button tone="outline" size="md" label="Request handicap change" onPress={() => setRequestOpen(true)} />
              </>
            )}
          </View>
        </View>
      </View>
    </Screen>
  );
}
