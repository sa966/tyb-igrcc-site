"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { EmptyState, Panel } from "@/components/ops/panel";
import { OpsButton } from "@/components/ops/controls";
import { formatDateSafe } from "@/lib/dates";
import { getErrorMessage } from "@/lib/errors";
import { getAccountSessions, revokeAccountSession } from "@/api/agents/account-sessions";
import { useCanManage } from "@/hooks/use-access";

/** Sign-ins for this account (device, app version, when), newest first. */
export function SessionsPanel({ accountId }: { accountId: string }) {
  const canManage = useCanManage("accounts");
  const queryClient = useQueryClient();
  const key = ["management", "accounts", accountId, "sessions"];
  const query = useQuery({ queryKey: key, queryFn: () => getAccountSessions(accountId), enabled: Boolean(accountId) });
  const revoke = useMutation({
    mutationFn: (sessionId: string) => revokeAccountSession(accountId, sessionId),
    onSuccess: () => {
      toast.success("Device signed out");
      void queryClient.invalidateQueries({ queryKey: key });
    },
    onError: (error) => toast.error(getErrorMessage(error, "Couldn't sign the device out")),
  });
  const sessions = query.data ?? [];

  return (
    <Panel title="Sessions">
      {sessions.length === 0 ? (
        <div className="p-3">
          <EmptyState label={query.isLoading ? "Loading…" : "No sign-ins yet"} />
        </div>
      ) : (
        <ul className="divide-y divide-border text-sm">
          {sessions.map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-3 p-3">
              <div className="min-w-0">
                <p className="font-medium text-foreground">
                  {s.device_name || (s.platform === "web" ? "Web browser" : "Unknown device")}
                  {s.app_version ? ` · app ${s.app_version}` : ""}
                </p>
                <p className="truncate text-xs text-muted-foreground">
                  Signed in {formatDateSafe(s.created_at, "PPP p")} · last seen {formatDateSafe(s.last_seen_at, "PPP p")}
                  {s.is_active ? "" : ` · ended${s.revoked_at ? ` ${formatDateSafe(s.revoked_at, "PPP p")}` : ""}`}
                </p>
              </div>
              {s.is_active ? (
                canManage ? (
                  <OpsButton size="sm" variant="outline" disabled={revoke.isPending} onClick={() => revoke.mutate(s.id)}>
                    Sign out this device
                  </OpsButton>
                ) : null
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
