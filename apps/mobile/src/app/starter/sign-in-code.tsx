import React, { useEffect, useState } from "react";
import { View } from "react-native";
import { router } from "expo-router";
import { ChevronLeft, KeyRound, Search } from "lucide-react-native";
import { Button, Field, Pressable, Text } from "@tyb/ui-native";
import { radius, semantic, spacing } from "@tyb/tokens";
import type { Account } from "@tyb/schema";
import type { DeskCode } from "@tyb/api-client";
import { client } from "../../lib/client";
import { useAuth } from "../../lib/auth-context";
import { RoleScreen } from "../../components/role-screen";
import { loadErrorMessage } from "../../components/load-state";

const REASON: Record<string, string> = {
  already_activated: "This member already has a password. They sign in with it, or tap “Forgot password”.",
  no_tybid: "This member has no Membership ID yet. Ask the club office to fix their record.",
  inactive: "This account is deactivated. Ask the club office.",
  tybid_ambiguous: "Two accounts share this Membership ID. Ask the club office to fix it first.",
};

/** Starter hands a one-time sign-in code to a member with no email, in person. */
export default function StarterSignInCodeScreen() {
  const { workspace } = useAuth();
  const [query, setQuery] = useState("");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [account, setAccount] = useState<Account | null>(null);
  const [searching, setSearching] = useState(false);
  const [issuing, setIssuing] = useState(false);
  const [result, setResult] = useState<DeskCode | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (account || !query.trim()) return;
    const t = setTimeout(async () => {
      setSearching(true);
      try {
        setAccounts((await client().searchAccounts(query.trim())).data);
      } catch {
        setAccounts([]);
      } finally {
        setSearching(false);
      }
    }, 300);
    return () => clearTimeout(t);
  }, [query, account]);

  async function issue() {
    if (!account) return;
    setIssuing(true);
    setError(null);
    try {
      const res = await client().issueDeskCode(account.id);
      if (res.issued) setResult(res);
      else setError(REASON[res.reason ?? ""] ?? "No code was issued.");
    } catch (e) {
      setError(loadErrorMessage(e));
    } finally {
      setIssuing(false);
    }
  }

  function reset() {
    setResult(null);
    setAccount(null);
    setQuery("");
    setAccounts([]);
    setError(null);
  }

  const name = (a: Account) => [a.first_name, a.last_name].filter(Boolean).join(" ");

  return (
    <RoleScreen workspace={workspace} activeTab="more">
      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.lg }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.replace("/starter/more")} style={{ width: 36, height: 36, borderRadius: radius.full, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, alignItems: "center", justifyContent: "center" }}>
            <ChevronLeft size={16} strokeWidth={2.8} color={semantic.colors.text} />
          </Pressable>
          <Text variant="label" style={{ color: semantic.colors.text }}>Member sign-in code</Text>
          <View style={{ width: 36 }} />
        </View>
      </View>

      <View style={{ paddingHorizontal: spacing.xl, paddingTop: spacing.xl, paddingBottom: spacing.xl5, gap: spacing.lgx }}>
        {result?.code ? (
          <View style={{ borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.brand, backgroundColor: semantic.colors.brandSoft, padding: spacing.xl, gap: spacing.md }}>
            <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 18 }}>{result.name}</Text>
            <Text variant="body" tone="textMuted" style={{ fontSize: 16 }}>Membership ID TYB/{result.tybid}</Text>
            <Text style={{ fontSize: 44, fontWeight: "800", letterSpacing: 8, color: semantic.colors.text, textAlign: "center", marginVertical: spacing.md }}>{result.code}</Text>
            <Text variant="body" style={{ color: semantic.colors.text, fontSize: 16 }}>
              In the TYB app: Activate with your Membership ID → enter {result.tybid} → I already have a code → enter this code → set a password.
            </Text>
            <Text variant="caption" tone="textMuted">Works once, for 24 hours. Only give it to the member in person.</Text>
            <Button label="Done" onPress={reset} />
          </View>
        ) : (
          <>
            <Text variant="body" tone="textMuted" style={{ fontSize: 16 }}>
              For members with no email. Check it's really them, then issue a code and let them type it into the app.
            </Text>
            {account ? (
              <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", borderRadius: radius.xl, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.lgx }}>
                <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 18, flexShrink: 1 }} numberOfLines={1}>{name(account)}</Text>
                <Pressable accessibilityRole="button" onPress={() => { setAccount(null); setError(null); }}>
                  <Text variant="meta" tone="brandStrong" style={{ fontWeight: "700" }}>Change</Text>
                </Pressable>
              </View>
            ) : (
              <>
                <Field
                  icon={Search}
                  label="Find member"
                  value={query}
                  onChangeText={(v) => { setQuery(v); if (!v.trim()) setAccounts([]); }}
                  placeholder="Name or membership ID"
                  autoCapitalize="none"
                  returnKeyType="search"
                />
                {searching ? <Text variant="caption" tone="textMuted">Searching…</Text> : null}
                {accounts.slice(0, 6).map((a) => (
                  <Pressable
                    key={a.id}
                    accessibilityRole="button"
                    onPress={() => { setAccount(a); setAccounts([]); }}
                    style={{ borderRadius: radius.lg, borderWidth: 1, borderColor: semantic.colors.borderLight, backgroundColor: semantic.colors.surface, padding: spacing.mdg }}
                  >
                    <Text variant="body" style={{ fontWeight: "700", color: semantic.colors.text, fontSize: 17 }}>{name(a)}</Text>
                    {a.membership_number ? <Text variant="caption" tone="textMuted">{a.membership_number}</Text> : null}
                  </Pressable>
                ))}
              </>
            )}
            {error ? <Text variant="body" style={{ color: semantic.colors.danger, fontSize: 16 }}>{error}</Text> : null}
            <Button icon={KeyRound} label={issuing ? "Issuing…" : "Issue sign-in code"} disabled={!account || issuing} onPress={() => void issue()} />
          </>
        )}
      </View>
    </RoleScreen>
  );
}
