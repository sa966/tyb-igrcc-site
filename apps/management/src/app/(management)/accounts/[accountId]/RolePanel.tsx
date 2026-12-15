"use client";

import { toast } from "sonner";

import { Panel } from "@/components/ops/panel";
import { OpsSelectContent, OpsSelectTrigger } from "@/components/ops/controls";
import { Select, SelectItem, SelectValue } from "@/components/ui/select";
import { getErrorMessage } from "@/lib/errors";
import { useAccountRole, useMyAccess, useRoles, useSetAccountRole } from "@/hooks/use-access";

const BUILT_IN = "builtin";

/** Admins only: which role decides this staff account's console access. */
export function RolePanel({ accountId, accountType }: { accountId: string; accountType?: string | null }) {
  const { data: me } = useMyAccess();
  const isAdmin = Boolean(me?.is_admin);
  const type = (accountType ?? "").toLowerCase();
  const applies = ["staff", "dev", "marshal"].includes(type);
  const current = useAccountRole(accountId, isAdmin && applies);
  const roles = useRoles(isAdmin && applies).data ?? [];
  const setRole = useSetAccountRole();
  if (!isAdmin || !applies) return null;

  const change = async (value: string) => {
    try {
      await setRole.mutateAsync({ accountId, roleId: value === BUILT_IN ? null : value });
      toast.success("Role updated");
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't change the role"));
    }
  };

  return (
    <Panel title="Role">
      <div className="flex items-center gap-3 p-3 text-sm">
        <Select value={current.data?.role_id ?? BUILT_IN} onValueChange={change} disabled={setRole.isPending || current.isLoading}>
          <OpsSelectTrigger className="w-64 text-sm">
            <SelectValue />
          </OpsSelectTrigger>
          <OpsSelectContent>
            <SelectItem value={BUILT_IN}>Built-in ({type === "marshal" ? "Marshal" : "Staff"})</SelectItem>
            {roles.filter((r) => !r.is_system).map((r) => (
              <SelectItem key={r.id} value={r.id}>
                {r.name}
              </SelectItem>
            ))}
          </OpsSelectContent>
        </Select>
      </div>
    </Panel>
  );
}
