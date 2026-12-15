"use client";

import { PageTitle } from "@/components/ops/page-kit";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { SelectionBar, useListSelection } from "@/components/ops/list-selection";
import { Checkbox } from "@/components/ui/checkbox";
import { useState } from "react";
import { Plus } from "lucide-react";
import { toast } from "sonner";

import { EmptyState, Panel } from "@/components/ops/panel";
import { OpsButton, OpsFormDialog, OpsInput } from "@/components/ops/controls";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import { Label } from "@/components/ui/label";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";
import type { AccessLevel, AccessResource, Role } from "@/api/agents/access";
import { useAccessResources, useDeleteRole, useRoles, useSaveRole } from "@/hooks/use-access";

type Level = AccessLevel | "none";
const LEVEL_OPTIONS: { value: Level; label: string }[] = [
  { value: "none", label: "None" },
  { value: "view", label: "View" },
  { value: "manage", label: "Manage" },
];

type Draft = { id?: string; name: string; description: string; permissions: Record<string, Level> };

function summary(role: Role, resources: AccessResource[]): string {
  const granted = resources.filter((r) => role.permissions[r.key]);
  if (granted.length === 0) return "No access";
  return granted.map((r) => `${r.label}${role.permissions[r.key] === "view" ? " (view)" : ""}`).join(", ");
}

/** Admin only: roles decide which console pages (and the API behind them)
 *  staff accounts can view or manage. */
export function RolesClient() {
  const roles = useRoles();
  const resources = useAccessResources().data ?? [];
  const save = useSaveRole();
  const remove = useDeleteRole();
  const { confirm, dialogProps } = useConfirm();
  const roleRows = roles.data ?? [];
  const selection = useListSelection(roleRows, (r) => r.id, (r) => !r.is_system);
  const [draft, setDraft] = useState<Draft | null>(null);

  const open = (role?: Role) =>
    setDraft({
      id: role?.id,
      name: role?.name ?? "",
      description: role?.description ?? "",
      permissions: Object.fromEntries(resources.map((r) => [r.key, role?.permissions[r.key] ?? "none"])),
    });

  const submit = async () => {
    if (!draft) return;
    try {
      await save.mutateAsync({
        id: draft.id,
        input: { name: draft.name.trim(), description: draft.description.trim() || null, permissions: draft.permissions },
      });
      toast.success(draft.id ? "Role updated" : "Role created");
      setDraft(null);
    } catch (error) {
      toast.error(getErrorMessage(error, "Couldn't save the role"));
    }
  };

  const setAll = (level: Level) =>
    draft && setDraft({ ...draft, permissions: Object.fromEntries(resources.map((r) => [r.key, level])) });

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Roles"
        actions={
          <OpsButton size="sm" onClick={() => open()}>
            <Plus className="h-4 w-4" aria-hidden /> New role
          </OpsButton>
        }
      />
      <Panel title="Role permissions">
        {(roles.data ?? []).length === 0 ? (
          <div className="p-3">
            <EmptyState label={roles.isLoading ? "Loading…" : "No roles yet"} />
          </div>
        ) : (
          <>
          <SelectionBar
            count={selection.selected.length}
            total={roleRows.filter(selection.canSelect).length}
            allSelected={selection.allSelected}
            onToggleAll={selection.toggleAll}
            onClear={selection.clear}
          >
            <BulkActionButton
              rows={selection.selected}
              label="Delete"
              done="deleted"
              variant="destructive"
              rowLabel={(r) => r.name}
              run={(r) => remove.mutateAsync(r.id)}
              onDone={selection.clear}
            />
          </SelectionBar>
          <ul className="divide-y divide-border text-sm">
            {roleRows.map((role) => (
              <li key={role.id} className="flex items-start justify-between gap-3 p-3">
                {selection.canSelect(role) ? (
                  <Checkbox
                    aria-label={`Select ${role.name}`}
                    checked={selection.isSelected(role)}
                    onCheckedChange={(on) => selection.toggle(role, on === true)}
                    className="mt-1"
                  />
                ) : (
                  <span className="w-4" />
                )}
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-foreground">
                    {role.name}
                    {role.is_system ? <span className="ml-2 text-xs text-muted-foreground">built-in</span> : null}
                    <span className="ml-2 text-xs text-muted-foreground">
                      · {role.account_count} account{role.account_count === 1 ? "" : "s"}
                    </span>
                  </p>
                  <p className="mt-0.5 text-xs text-muted-foreground">{summary(role, resources)}</p>
                </div>
                <div className="flex shrink-0 gap-2">
                  <OpsButton size="sm" variant="outline" onClick={() => open(role)}>
                    Edit
                  </OpsButton>
                  {role.is_system ? null : (
                    <OpsButton
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        confirm({
                          title: `Delete ${role.name}?`,
                          confirmLabel: "Delete role",
                          onConfirm: async () => {
                            await remove.mutateAsync(role.id);
                            toast.success("Role deleted");
                          },
                        })
                      }
                    >
                      Delete
                    </OpsButton>
                  )}
                </div>
              </li>
            ))}
          </ul>
          </>
        )}
      </Panel>

      <OpsFormDialog
        as="sheet"
        open={Boolean(draft)}
        onOpenChange={(next) => !next && setDraft(null)}
        title={draft?.id ? "Edit role" : "New role"}
        onSubmit={submit}
        submitLabel={draft?.id ? "Save role" : "Create role"}
        isSubmitting={save.isPending}
        size="xl"
      >
        {draft ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="role-name">Name</Label>
                <OpsInput
                  id="role-name"
                  required
                  value={draft.name}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="role-description">Description</Label>
                <OpsInput
                  id="role-description"
                  value={draft.description}
                  onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                />
              </div>
            </div>
            <div className="flex items-center justify-between">
              <Label>Access</Label>
              <div className="flex gap-1 text-xs">
                {LEVEL_OPTIONS.map((o) => (
                  <button key={o.value} type="button" className="rounded px-2 py-1 text-muted-foreground hover:bg-muted" onClick={() => setAll(o.value)}>
                    All {o.label.toLowerCase()}
                  </button>
                ))}
              </div>
            </div>
            <div className="divide-y divide-border rounded-md border border-border">
              {resources.map((r) => (
                <div key={r.key} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                  <span className="text-foreground">{r.label}</span>
                  <div role="radiogroup" aria-label={r.label} className="flex overflow-hidden rounded-md border border-border">
                    {LEVEL_OPTIONS.map((o) => {
                      const selected = draft.permissions[r.key] === o.value;
                      return (
                        <button
                          key={o.value}
                          type="button"
                          role="radio"
                          aria-checked={selected}
                          onClick={() => setDraft({ ...draft, permissions: { ...draft.permissions, [r.key]: o.value } })}
                          className={cn(
                            "px-3 py-1 text-xs",
                            selected ? "bg-primary text-primary-foreground" : "bg-card text-muted-foreground hover:bg-muted",
                          )}
                        >
                          {o.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </>
        ) : null}
      </OpsFormDialog>
      <ConfirmDialog {...dialogProps} busy={remove.isPending} />
    </div>
  );
}
