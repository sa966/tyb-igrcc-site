"use client";

import { PageTitle, RowMenu, TabNav } from "@/components/ops/page-kit";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { BulkActionButton } from "@/components/ops/bulk-action-button";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { toast } from "sonner";

import { AppDataTable } from "@/components/ui/app-table";
import {
  AppDetailDialog,
  AppDialogActionButton,
  AppFormDialog,
} from "@/components/ui/app-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { StatusBadge } from "@/components/ui/status-badge";
import { InfoGrid } from "@/components/ui/info-grid";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { Hole, TeeBox } from "@/api/schemas/course.schema";
import type { CreateScorecardRequest, Scorecard } from "@/api/schemas/scorecards.schema";
import {
  useCreateScorecard,
  useDeleteScorecard,
  useScorecard,
  useScorecards,
  useUpdateScorecard,
} from "@/hooks/api/use-scorecards";
import {
  useCreateHole,
  useCreateTeeBox,
  useDeleteHole,
  useDeleteTeeBox,
  useHoles,
  useTeeBoxes,
  useUpdateHole,
  useUpdateTeeBox,
} from "@/hooks/api/use-course";
import { ScorecardMatrix } from "@/components/scorecards/scorecard-matrix";
import { getErrorMessage } from "@/lib/errors";
import { ConfirmDialog, useConfirm } from "@/components/ui/confirm-dialog";
import { cn } from "@/lib/utils";
import { useCanManage } from "@/hooks/use-access";

type ScorecardFormState = {
  name: string;
  description: string;
  holeType: string;
  holeCount: string;
  isDefault: boolean;
  isActive: boolean;
};

const INITIAL_SCORECARD_FORM: ScorecardFormState = {
  name: "",
  description: "",
  holeType: "full_18",
  holeCount: "18",
  isDefault: false,
  isActive: true,
};

type TeeBoxFormState = {
  name: string;
  color: string;
  courseRating: string;
  slopeRating: string;
  isDefault: boolean;
  isActive: boolean;
  holeMeters: Record<string, string>;
};

const INITIAL_TEE_BOX_FORM: TeeBoxFormState = {
  name: "",
  color: "",
  courseRating: "",
  slopeRating: "",
  isDefault: false,
  isActive: true,
  holeMeters: {},
};

type HoleFormState = {
  name: string;
  description: string;
  holeNumber: string;
  par: string;
  strokeIndex: string;
  yardage: string;
  isActive: boolean;
};

const INITIAL_HOLE_FORM: HoleFormState = {
  name: "",
  description: "",
  holeNumber: "",
  par: "",
  strokeIndex: "",
  yardage: "",
  isActive: true,
};

export const ScorecardsClient = () => {
  const canManage = useCanManage();
  const [page, setPage] = useUrlNumber("page", 1);
  const [pageSize, setPageSize] = useUrlNumber("size", 10);
  const [searchTerm, setSearchTerm] = useUrlState("q", "");
  const search = useDebouncedValue(searchTerm.trim());
  const [showForm, setShowForm] = useState(false);
  const [formMode, setFormMode] = useState<"create" | "edit">("create");
  const [activeScorecardId, setActiveScorecardId] = useState<string | null>(null);
  const [editingScorecardId, setEditingScorecardId] = useState<string | null>(null);
  const [scorecardForm, setScorecardForm] = useState<ScorecardFormState>(INITIAL_SCORECARD_FORM);
  const [scorecardAssignments, setScorecardAssignments] = useState<Record<string, string[]>>({});
  const [activePanel, setActivePanel] = useUrlState<"scorecards" | "tee-boxes" | "holes">("tab", "scorecards", ["scorecards", "tee-boxes", "holes"]);
  const [teeBoxDialog, setTeeBoxDialog] = useState<{ mode: "create" | "edit"; teeBox?: TeeBox | null } | null>(
    null,
  );
  const [teeBoxForm, setTeeBoxForm] = useState<TeeBoxFormState>(INITIAL_TEE_BOX_FORM);
  const [holeDialog, setHoleDialog] = useState<{ mode: "create" | "edit"; hole?: Hole | null } | null>(null);
  const [holeForm, setHoleForm] = useState<HoleFormState>(INITIAL_HOLE_FORM);

  const scorecardsQuery = useScorecards({
    search: search || undefined,
    page,
    pageSize,
  });
  const teeBoxesQuery = useTeeBoxes({ pageSize: 200 });
  const holesQuery = useHoles({ pageSize: 200 });

  const createScorecardMutation = useCreateScorecard();
  const updateScorecardMutation = useUpdateScorecard();
  const deleteScorecardMutation = useDeleteScorecard();
  const detailScorecardQuery = useScorecard(activeScorecardId ?? undefined);
  const createTeeBoxMutation = useCreateTeeBox();
  const updateTeeBoxMutation = useUpdateTeeBox();
  const deleteTeeBoxMutation = useDeleteTeeBox();
  const createHoleMutation = useCreateHole();
  const updateHoleMutation = useUpdateHole();
  const deleteHoleMutation = useDeleteHole();
  // Deletes here cascade to course data rounds are scored against, so each
  // one goes through an explicit confirmation step.
  const { confirm, dialogProps: confirmDialogProps } = useConfirm();

  const scorecards = scorecardsQuery.data?.items ?? [];
  const teeBoxes = useMemo(() => teeBoxesQuery.data?.items ?? [], [teeBoxesQuery.data?.items]);
  const holes = useMemo(() => holesQuery.data?.items ?? [], [holesQuery.data?.items]);
  const filteredHoles = useMemo(
    () => getHolesForType(scorecardForm.holeType, holes),
    [scorecardForm.holeType, holes],
  );
  const panelOptions: { id: "scorecards" | "tee-boxes" | "holes"; label: string }[] = [
    { id: "scorecards", label: "Scorecards" },
    { id: "tee-boxes", label: "Tee boxes" },
    { id: "holes", label: "Holes" },
  ];


  const prevFilteredHolesRef = useRef(filteredHoles);
  const prevTeeBoxesRef = useRef(teeBoxes);
  useEffect(() => {
    const holeSetChanged = 
      prevFilteredHolesRef.current.length !== filteredHoles.length ||
      !filteredHoles.every((h, idx) => prevFilteredHolesRef.current[idx]?.id === h.id);
    const teeBoxesChanged = 
      prevTeeBoxesRef.current.length !== teeBoxes.length ||
      !teeBoxes.every((tb, idx) => prevTeeBoxesRef.current[idx]?.id === tb.id);

    if (holeSetChanged || teeBoxesChanged) {
       
      setScorecardAssignments((prev) => {
        const next: Record<string, string[]> = {};
        const allTeeBoxIds = teeBoxes.map((tb) => tb.id);
        
        // Check if the hole set has changed (different hole type selected)
        const prevHoleIds = new Set(Object.keys(prev));
        const currentHoleIds = new Set(filteredHoles.map((h) => h.id));
        const holeSetChanged = 
          prevHoleIds.size !== currentHoleIds.size ||
          !Array.from(currentHoleIds).every((id) => prevHoleIds.has(id));
        
        filteredHoles.forEach((hole) => {
          // If hole set changed (new hole type), auto-select all tee boxes
          // Otherwise, preserve existing assignments
          if (holeSetChanged) {
            next[hole.id] = allTeeBoxIds;
          } else {
            next[hole.id] = prev[hole.id] ?? allTeeBoxIds;
          }
        });
        
        return next;
      });
      prevFilteredHolesRef.current = filteredHoles;
      prevTeeBoxesRef.current = teeBoxes;
    }
  }, [filteredHoles, teeBoxes]);

  const openCreateForm = () => {
    setFormMode("create");
    setEditingScorecardId(null);
    setScorecardForm(INITIAL_SCORECARD_FORM);
    setScorecardAssignments({});
    setShowForm(true);
  };

  const openEditForm = (scorecard: Scorecard) => {
    // Close detail dialog first
    setActiveScorecardId(null);
    setFormMode("edit");
    setEditingScorecardId(scorecard.id);
    setScorecardForm({
      name: scorecard.name ?? "",
      description: scorecard.description ?? "",
      holeType: scorecard.holeType ?? "full_18",
      holeCount: scorecard.holeCount ? String(scorecard.holeCount) : "",
      isDefault: Boolean(scorecard.isDefault),
      isActive: Boolean(scorecard.isActive),
    });
    // Extract tee box IDs from the holes array (handle both string IDs and objects)
    setScorecardAssignments(
      (scorecard.holes ?? []).reduce<Record<string, string[]>>((acc, hole) => {
        if (hole.holeId) {
          const teeBoxIds = (hole.teeBoxes ?? []).map((tb: string | TeeBox) => 
            typeof tb === "string" ? tb : tb?.id || ""
          ).filter(Boolean);
          acc[hole.holeId] = teeBoxIds;
        }
        return acc;
      }, {}),
    );
    setShowForm(true);
  };

  const handleScorecardSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    
    // Prevent double submission
    if (createScorecardMutation.isPending || updateScorecardMutation.isPending) {
      return;
    }
    
    if (!scorecardForm.name.trim()) {
      toast.error("Scorecard name is required");
      return;
    }

    const holesAssignments = Object.entries(scorecardAssignments)
      .map(([holeId, teeBoxes]) => ({
        holeId,
        teeBoxes: teeBoxes.filter(Boolean),
      }))
      .filter((assignment) => assignment.teeBoxes.length > 0);

    if (holesAssignments.length === 0) {
      toast.error("Assign at least one tee box to a hole.");
      return;
    }

    const payload = {
      name: scorecardForm.name.trim(),
      description: scorecardForm.description.trim() || undefined,
      holeType: scorecardForm.holeType || undefined,
      holeCount: scorecardForm.holeCount ? Number(scorecardForm.holeCount) : undefined,
      isDefault: scorecardForm.isDefault,
      isActive: scorecardForm.isActive,
      holes: holesAssignments,
    };

    if (formMode === "create") {
      createScorecardMutation.mutate(payload as CreateScorecardRequest, {
        onSuccess: () => {
          toast.success("Scorecard created");
          setShowForm(false);
          setFormMode("create");
          setEditingScorecardId(null);
          setScorecardForm(INITIAL_SCORECARD_FORM);
          setScorecardAssignments({});
        },
        onError: (error) => toast.error(getErrorMessage(error, "Unable to create scorecard")),
      });
    } else if (editingScorecardId) {
      updateScorecardMutation.mutate(
        { scorecardId: editingScorecardId, payload },
        {
          onSuccess: () => {
            toast.success("Scorecard updated");
            setShowForm(false);
            setFormMode("create");
            setEditingScorecardId(null);
            setScorecardForm(INITIAL_SCORECARD_FORM);
            setScorecardAssignments({});
          },
          onError: (error) => toast.error(getErrorMessage(error, "Unable to update scorecard")),
        },
      );
    }
  };

  const toggleTeeBoxAssignment = (holeId: string, teeBoxId: string) => {
    setScorecardAssignments((prev) => {
      const current = prev[holeId] ?? [];
      const exists = current.includes(teeBoxId);
      const updated = exists ? current.filter((id) => id !== teeBoxId) : [...current, teeBoxId];
      return {
        ...prev,
        [holeId]: updated,
      };
    });
  };

  const buildHoleMetersMap = useCallback(
    (teeBox?: TeeBox | null) => {
      const map: Record<string, string> = {};
      holes.forEach((hole) => {
        const match = teeBox?.holes?.find((entry) => entry.holeId === hole.id);
        map[hole.id] = match?.meters !== null && match?.meters !== undefined ? String(match.meters) : "";
      });
      return map;
    },
    [holes],
  );

  const openTeeBoxDialog = useCallback(
    (mode: "create" | "edit", teeBox?: TeeBox) => {
      if (mode === "create") {
        setTeeBoxForm({ ...INITIAL_TEE_BOX_FORM, holeMeters: buildHoleMetersMap() });
      } else if (teeBox) {
        setTeeBoxForm({
          name: teeBox.name ?? "",
          color: teeBox.color ?? "",
          courseRating: teeBox.courseRating != null ? String(teeBox.courseRating) : "",
          slopeRating: teeBox.slopeRating != null ? String(teeBox.slopeRating) : "",
          isDefault: Boolean(teeBox.isDefault),
          isActive: Boolean(teeBox.isActive),
          holeMeters: buildHoleMetersMap(teeBox),
        });
      }
      setTeeBoxDialog({ mode, teeBox });
    },
    [buildHoleMetersMap],
  );

  const handleTeeBoxSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!teeBoxForm.name.trim()) {
      toast.error("Tee box name is required");
      return;
    }

    const holePayload = Object.entries(teeBoxForm.holeMeters)
      .map(([holeId, value]) => {
        const parsed = parseNumberInput(value);
        return parsed !== undefined
          ? {
              holeId,
              meters: parsed,
            }
          : null;
      })
      .filter((entry): entry is { holeId: string; meters: number } => Boolean(entry));

    const payload = {
      name: teeBoxForm.name.trim(),
      color: teeBoxForm.color.trim() || undefined,
      courseRating: parseNumberInput(teeBoxForm.courseRating),
      slopeRating: parseNumberInput(teeBoxForm.slopeRating),
      isDefault: teeBoxForm.isDefault,
      isActive: teeBoxForm.isActive,
      holes: holePayload,
    };

    if (teeBoxDialog?.mode === "edit" && teeBoxDialog.teeBox) {
      updateTeeBoxMutation.mutate(
        { teeBoxId: teeBoxDialog.teeBox.id, payload },
        {
          onSuccess: () => {
            toast.success("Tee box updated");
            setTeeBoxDialog(null);
          },
          onError: (error) => toast.error(getErrorMessage(error, "Unable to update tee box")),
        },
      );
    } else {
      createTeeBoxMutation.mutate(payload, {
        onSuccess: () => {
          toast.success("Tee box created");
          setTeeBoxDialog(null);
        },
        onError: (error) => toast.error(getErrorMessage(error, "Unable to create tee box")),
      });
    }
  };

  const handleDeleteTeeBox = useCallback(
    (teeBoxId: string) => {
      confirm({
        title: "Delete tee box?",
        confirmLabel: "Delete tee box",
        onConfirm: () =>
          deleteTeeBoxMutation.mutateAsync(teeBoxId, {
            onSuccess: () => toast.success("Tee box deleted"),
          }),
      });
    },
    [confirm, deleteTeeBoxMutation],
  );

  const openHoleDialog = (mode: "create" | "edit", hole?: Hole) => {
    if (mode === "create") {
      setHoleForm(INITIAL_HOLE_FORM);
    } else if (hole) {
      setHoleForm({
        name: hole.name ?? "",
        description: hole.description ?? "",
        holeNumber: hole.holeNumber != null ? String(hole.holeNumber) : "",
        par: hole.par != null ? String(hole.par) : "",
        strokeIndex: hole.strokeIndex != null ? String(hole.strokeIndex) : "",
        yardage: hole.yardage != null ? String(hole.yardage) : "",
        isActive: Boolean(hole.isActive),
      });
    }
    setHoleDialog({ mode, hole });
  };

  const handleHoleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!holeForm.name.trim()) {
      toast.error("Hole name is required");
      return;
    }
    if (!holeForm.holeNumber.trim()) {
      toast.error("Hole number is required");
      return;
    }

    const payload = {
      name: holeForm.name.trim(),
      description: holeForm.description.trim() || undefined,
      holeNumber: Number.parseInt(holeForm.holeNumber, 10),
      par: parseNumberInput(holeForm.par),
      strokeIndex: parseNumberInput(holeForm.strokeIndex),
      yardage: parseNumberInput(holeForm.yardage),
      isActive: holeForm.isActive,
    };

    if (holeDialog?.mode === "edit" && holeDialog.hole) {
      updateHoleMutation.mutate(
        { holeId: holeDialog.hole.id, payload },
        {
          onSuccess: () => {
            toast.success("Hole updated");
            setHoleDialog(null);
          },
          onError: (error) => toast.error(getErrorMessage(error, "Unable to update hole")),
        },
      );
    } else {
      createHoleMutation.mutate(payload, {
        onSuccess: () => {
          toast.success("Hole created");
          setHoleDialog(null);
        },
        onError: (error) => toast.error(getErrorMessage(error, "Unable to create hole")),
      });
    }
  };

  const handleDeleteHole = useCallback(
    (holeId: string) => {
      confirm({
        title: "Delete hole?",
        confirmLabel: "Delete hole",
        onConfirm: () =>
          deleteHoleMutation.mutateAsync(holeId, {
            onSuccess: () => toast.success("Hole deleted"),
          }),
      });
    },
    [confirm, deleteHoleMutation],
  );

  const handleDeleteScorecard = useCallback(
    (scorecardId: string) => {
      confirm({
        title: "Delete scorecard?",
        confirmLabel: "Delete scorecard",
        onConfirm: () =>
          deleteScorecardMutation.mutateAsync(scorecardId, {
            onSuccess: () => {
              toast.success("Scorecard deleted");
              setActiveScorecardId((current) => (current === scorecardId ? null : current));
            },
          }),
      });
    },
    [confirm, deleteScorecardMutation],
  );

  const columns = useMemo<ColumnDef<Scorecard>[]>(() => {
    return [
      {
        accessorKey: "name",
        header: "Scorecard",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="font-semibold text-foreground">{row.original.name}</span>
            <span className="text-xs text-muted-foreground">{row.original.description ?? "—"}</span>
          </div>
        ),
      },
      {
        accessorKey: "holeType",
        header: "Hole type",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">
            {row.original.holeType?.replace("_", " ") ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "holeCount",
        header: "Holes",
        cell: ({ row }) => <span className="text-sm text-foreground">{row.original.holeCount ?? "—"}</span>,
      },
      {
        accessorKey: "isDefault",
        header: "Default",
        cell: ({ row }) => (
          <StatusBadge tone={row.original.isDefault ? "accent" : "neutral"}>
            {row.original.isDefault ? "Default" : "Custom"}
          </StatusBadge>
        ),
      },
      {
        accessorKey: "isActive",
        header: "Active",
        cell: ({ row }) => (
          <StatusBadge tone={row.original.isActive ? "success" : "neutral"}>
            {row.original.isActive ? "Active" : "Inactive"}
          </StatusBadge>
        ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <RowMenu
            actions={[
              { label: "Details", onSelect: () => setActiveScorecardId(row.original.id) },
              { label: "Edit", hidden: !canManage, onSelect: () => openEditForm(row.original) },
              {
                label: "Delete",
                destructive: true,
                separated: true,
                hidden: !canManage,
                onSelect: () => handleDeleteScorecard(row.original.id),
              },
            ]}
          />
        ),
      },
    ];
  }, [canManage, handleDeleteScorecard]);

  const teeBoxColumns = useMemo<ColumnDef<TeeBox>[]>(() => {
    return [
      {
        accessorKey: "name",
        header: "Tee box",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="font-semibold text-foreground">{row.original.name}</span>
            <span className="text-xs text-muted-foreground">{row.original.color ?? "—"}</span>
          </div>
        ),
      },
      {
        accessorKey: "holes",
        header: "Holes",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">{row.original.holes?.length ?? 0}</span>
        ),
      },
      {
        accessorKey: "isDefault",
        header: "Default",
        cell: ({ row }) => (
          <StatusBadge tone="neutral">{row.original.isDefault ? "Default" : "Custom"}</StatusBadge>
        ),
      },
      {
        accessorKey: "isActive",
        header: "Active",
        cell: ({ row }) => (
          <StatusBadge tone="success">{row.original.isActive ? "Active" : "Inactive"}</StatusBadge>
        ),
      },
      {
        id: "tee-box-actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <RowMenu
            actions={[
              { label: "Edit", hidden: !canManage, onSelect: () => openTeeBoxDialog("edit", row.original) },
              { label: "Delete", destructive: true, hidden: !canManage, onSelect: () => handleDeleteTeeBox(row.original.id) },
            ]}
          />
        ),
      },
    ];
  }, [canManage, handleDeleteTeeBox, openTeeBoxDialog]);

  const holeColumns = useMemo<ColumnDef<Hole>[]>(() => {
    return [
      {
        accessorKey: "holeNumber",
        header: "Hole",
        cell: ({ row }) => (
          <span className="font-semibold text-foreground">{row.original.holeNumber ?? "—"}</span>
        ),
      },
      {
        accessorKey: "name",
        header: "Name",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className="text-sm text-foreground">{row.original.name}</span>
            <span className="text-xs text-muted-foreground">{row.original.description ?? "—"}</span>
          </div>
        ),
      },
      {
        accessorKey: "par",
        header: "Par",
        cell: ({ row }) => <span className="text-sm text-foreground">{row.original.par ?? "—"}</span>,
      },
      {
        accessorKey: "strokeIndex",
        header: "Stroke index",
        cell: ({ row }) => (
          <span className="text-sm text-foreground">{row.original.strokeIndex ?? "—"}</span>
        ),
      },
      {
        accessorKey: "yardage",
        header: "Meters",
        cell: ({ row }) => <span className="text-sm text-foreground">{row.original.yardage ?? "—"}</span>,
      },
      {
        accessorKey: "isActive",
        header: "Active",
        cell: ({ row }) => (
          <StatusBadge tone="success">{row.original.isActive ? "Active" : "Inactive"}</StatusBadge>
        ),
      },
      {
        id: "hole-actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <RowMenu
            actions={[
              { label: "Edit", hidden: !canManage, onSelect: () => openHoleDialog("edit", row.original) },
              { label: "Delete", destructive: true, hidden: !canManage, onSelect: () => handleDeleteHole(row.original.id) },
            ]}
          />
        ),
      },
    ];
  }, [canManage, handleDeleteHole]);

  const detailSections = useMemo(() => {
    if (!detailScorecardQuery.data) return [];
    const scorecard = detailScorecardQuery.data;
    return [
      {
        title: "Overview",
        content: (
          <InfoGrid
            rows={[
              { label: "Name", value: scorecard.name },
              { label: "Hole type", value: scorecard.holeType ?? "—" },
              { label: "Hole count", value: scorecard.holeCount ?? "—" },
              { label: "Default", value: scorecard.isDefault ? "Yes" : "No" },
              { label: "Active", value: scorecard.isActive ? "Yes" : "No" },
              { label: "Description", value: scorecard.description ?? "—" },
            ]}
          />
        ),
      },
      {
        title: "Holes & tee boxes",
        content: (
          <div className="max-h-[360px] overflow-auto rounded-lg border border-border bg-card">
            <table className="w-full text-left text-sm text-foreground">
              <thead className="sticky top-0 bg-muted text-xs uppercase text-muted-foreground">
                <tr>
                  <th className="px-3 py-2">Hole</th>
                  <th className="px-3 py-2">Par</th>
                  <th className="px-3 py-2">SI</th>
                  <th className="px-3 py-2">Tee boxes</th>
                </tr>
              </thead>
              <tbody>
                {(scorecard.holes ?? []).map((hole) => {
                  const teeBoxesArray = hole.teeBoxes ?? [];
                  
                  return (
                    <tr key={hole.holeId ?? hole.id} className="border-t border-border">
                      <td className="px-3 py-2 text-xs font-semibold">
                        {hole.holeNumber ?? "—"}
                      </td>
                      <td className="px-3 py-2 text-xs text-muted-foreground">
                        {hole.par ?? "—"}
                      </td>
                      <td className="px-3 py-2 text-xs text-muted-foreground">
                        {hole.strokeIndex ?? "—"}
                      </td>
                      <td className="px-3 py-2 text-xs text-muted-foreground">
                        {teeBoxesArray.length > 0 ? (
                          <div className="flex flex-col gap-1">
                            {teeBoxesArray.map((tb: string | TeeBox, idx: number) => {
                              if (typeof tb === "string") {
                                return <span key={idx}>{tb}</span>;
                              }
                              const name = tb?.name || "Unknown";
                              const color = tb?.color || "";
                              
                              return (
                                <div key={idx} className="flex items-center gap-2">
                                  <span className="font-medium">{name}</span>
                                  {color && (
                                    <span
                                      className="inline-block h-3 w-3 rounded-full border border-primary/20"
                                      style={{ backgroundColor: color.toLowerCase() }}
                                      title={color}
                                    />
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        ) : (
                          <span className="text-muted-foreground italic">No tee boxes</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ),
      },
      {
        title: "Scorecard layout",
        content: (
          <ScorecardMatrix
            scorecard={scorecard}
            holes={holes}
            teeBoxes={teeBoxes}
            variant="compact"
          />
        ),
      },
    ];
  }, [detailScorecardQuery.data, holes, teeBoxes]);

  return (
    <div className="flex flex-col gap-6">
      <ConfirmDialog {...confirmDialogProps} />
      <PageTitle
        title="Course setup"
        actions={
          <TabNav
            label="Course setup sections"
            tabs={panelOptions.map(({ id, label }) => ({ label, value: id }))}
            value={activePanel}
            onChange={(value) => setActivePanel(value as typeof activePanel)}
          />
        }
      />

      {activePanel === "scorecards" ? (
        <AppDataTable<Scorecard>
          data={scorecards}
          columns={columns}
          isLoading={scorecardsQuery.isLoading}
          selection={{
            getRowId: (row) => row.id,
            exportName: "scorecards",
            actions: canManage
              ? (rows, clear) => (
                  <BulkActionButton
                    rows={rows}
                    label="Delete"
                    done="deleted"
                    variant="destructive"
                    rowLabel={(row) => row.name ?? row.id}
                    run={(row) => deleteScorecardMutation.mutateAsync(row.id)}
                    onDone={clear}
                  />
                )
              : undefined,
          }}
          onRowClick={(scorecard) => openEditForm(scorecard)}
          search={{
            value: searchTerm,
            onChange: (value) => {
              setSearchTerm(value);
              setPage(1);
            },
            placeholder: "Search scorecards",
          }}
          pagination={{
            page,
            pageSize,
            total: scorecardsQuery.data?.total ?? scorecards.length,
            onPageChange: setPage,
            onPageSizeChange: (size) => {
              setPageSize(size);
              setPage(1);
            },
            showPageSizeControl: true,
            label: "Scorecards",
          }}
          actions={
            canManage ? (
              <Button
                className="rounded-md bg-foreground px-6 text-white shadow-lg hover:bg-primary"
                onClick={openCreateForm}
              >
                Create scorecard
              </Button>
            ) : null
          }
          emptyState={{
            title: "No scorecards found",
          }}
        />
      ) : null}

      {activePanel === "tee-boxes" ? (
        <AppDataTable<TeeBox>
          data={teeBoxes}
          columns={teeBoxColumns}
          isLoading={teeBoxesQuery.isLoading}
          selection={{
            getRowId: (row) => row.id,
            exportName: "tee-boxes",
            actions: canManage
              ? (rows, clear) => (
                  <BulkActionButton
                    rows={rows}
                    label="Delete"
                    done="deleted"
                    variant="destructive"
                    rowLabel={(row) => row.name ?? row.id}
                    run={(row) => deleteTeeBoxMutation.mutateAsync(row.id)}
                    onDone={clear}
                  />
                )
              : undefined,
          }}
          onRowClick={(teeBox) => openTeeBoxDialog("edit", teeBox)}
          header={
            <div>
              <p className="text-sm font-semibold text-foreground">Tee boxes</p>
              <p className="text-xs text-muted-foreground">
                Yardages and colours used on scorecards.
              </p>
            </div>
          }
          actions={
            canManage ? (
              <Button className="rounded-md bg-foreground px-5 text-white" onClick={() => openTeeBoxDialog("create")}>
                Create tee box
              </Button>
            ) : null
          }
          emptyState={{
            title: "No tee boxes configured",
          }}
        />
      ) : null}

      {activePanel === "holes" ? (
        <AppDataTable<Hole>
          data={holes}
          columns={holeColumns}
          isLoading={holesQuery.isLoading}
          selection={{
            getRowId: (row) => row.id,
            exportName: "holes",
            actions: canManage
              ? (rows, clear) => (
                  <BulkActionButton
                    rows={rows}
                    label="Delete"
                    done="deleted"
                    variant="destructive"
                    rowLabel={(row) => `Hole ${row.holeNumber ?? row.id}`}
                    run={(row) => deleteHoleMutation.mutateAsync(row.id)}
                    onDone={clear}
                  />
                )
              : undefined,
          }}
          onRowClick={(hole) => openHoleDialog("edit", hole)}
          header={
            <div>
              <p className="text-sm font-semibold text-foreground">Course holes</p>
              <p className="text-xs text-muted-foreground">
                Par, stroke index and order.
              </p>
            </div>
          }
          actions={
            canManage ? (
              <Button className="rounded-md bg-foreground px-5 text-white" onClick={() => openHoleDialog("create")}>
                Create hole
              </Button>
            ) : null
          }
          emptyState={{
            title: "No holes yet",
          }}
        />
      ) : null}

      <AppFormDialog
        as="sheet"
        open={showForm}
        onOpenChange={(open) => {
          setShowForm(open);
          if (!open) {
            setFormMode("create");
            setEditingScorecardId(null);
            setScorecardForm(INITIAL_SCORECARD_FORM);
            setScorecardAssignments({});
          }
        }}
        title={formMode === "create" ? "Create scorecard" : "Update scorecard"}
        onSubmit={handleScorecardSubmit}
        submitLabel={formMode === "create" ? "Create scorecard" : "Save changes"}
        isSubmitting={createScorecardMutation.isPending || updateScorecardMutation.isPending}
        contentClassName="pb-8"
        size="xl"
      >
        {(() => {
          const isScorecardLoading = createScorecardMutation.isPending || updateScorecardMutation.isPending;
          return (
            <div className="grid gap-3 pb-6">
              <Field label="Name">
                <Input
                  value={scorecardForm.name}
                  onChange={(event) => setScorecardForm((prev) => ({ ...prev, name: event.target.value }))}
                  placeholder="Championship - Full 18"
                  className="rounded-lg border border-border bg-card px-3 py-2 text-sm"
                  disabled={isScorecardLoading}
                />
              </Field>
              <Field label="Description">
                <Input
                  value={scorecardForm.description}
                  onChange={(event) =>
                    setScorecardForm((prev) => ({ ...prev, description: event.target.value }))
                  }
                  placeholder="Optional summary"
                  disabled={isScorecardLoading}
                />
              </Field>
              <Field label="Hole type">
                <Select
                  value={scorecardForm.holeType}
                  onValueChange={(value) => setScorecardForm((prev) => ({ ...prev, holeType: value }))}
                  disabled={isScorecardLoading}
                >
                  <SelectTrigger className="h-10 rounded-lg border border-primary/20 bg-card px-3 text-sm">
                    <SelectValue placeholder="Select hole type" />
                  </SelectTrigger>
                  <SelectContent className="rounded-lg border border-primary/20 bg-card">
                    <SelectItem value="full_18">Full 18</SelectItem>
                    <SelectItem value="front_9">Front 9</SelectItem>
                    <SelectItem value="back_9">Back 9</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
              <Field label="Hole count">
                <Input
                  type="number"
                  min="1"
                  value={scorecardForm.holeCount}
                  onChange={(event) => setScorecardForm((prev) => ({ ...prev, holeCount: event.target.value }))}
                  disabled={isScorecardLoading}
                />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <label className="flex items-center gap-2 text-sm text-foreground">
                  <Checkbox
                    checked={scorecardForm.isDefault}
                    onCheckedChange={(checked) =>
                      setScorecardForm((prev) => ({ ...prev, isDefault: Boolean(checked) }))
                    }
                    disabled={isScorecardLoading}
                  />
                  <span>Set as default</span>
                </label>
                <label className="flex items-center gap-2 text-sm text-foreground">
                  <Checkbox
                    checked={scorecardForm.isActive}
                    onCheckedChange={(checked) =>
                      setScorecardForm((prev) => ({ ...prev, isActive: Boolean(checked) }))
                    }
                    disabled={isScorecardLoading}
                  />
                  <span>Active</span>
                </label>
              </div>
          <div className="rounded-lg border border-border bg-card">
            <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-foreground">Hole assignments</p>
                <p className="text-xs text-muted-foreground">
                  Pick the tee boxes used on each hole.
                </p>
              </div>
              <p className="text-[11px] text-muted-foreground">
                {filteredHoles.length} holes • {teeBoxes.length} tee boxes
              </p>
            </div>
            <div className="max-h-[360px] overflow-y-auto divide-y divide-muted">
              {filteredHoles.length === 0 ? (
                <div className="px-4 py-6 text-sm text-muted-foreground">
                  No holes yet. Add them first.
                </div>
              ) : (
                filteredHoles.map((hole) => (
                  <div key={hole.id} className="px-4 py-3">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-sm font-semibold text-foreground">
                          Hole {hole.holeNumber ?? "—"}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          Par {hole.par ?? "—"} • Stroke index {hole.strokeIndex ?? "—"}
                        </p>
                      </div>
                      <span className="text-[11px] text-muted-foreground">
                        {(scorecardAssignments[hole.id] ?? []).length} tee boxes
                      </span>
                    </div>
                    {teeBoxes.length === 0 ? (
                      <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-700">
                        Add tee boxes first.
                      </p>
                    ) : (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {teeBoxes.map((teeBox) => {
                          const selected = (scorecardAssignments[hole.id] ?? []).includes(teeBox.id);
                          return (
                            <button
                              type="button"
                              key={`${hole.id}-${teeBox.id}`}
                              onClick={() => toggleTeeBoxAssignment(hole.id, teeBox.id)}
                              disabled={isScorecardLoading || !canManage}
                              className={cn(
                                "rounded-full border px-3 py-1 text-xs font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 disabled:opacity-50 disabled:cursor-not-allowed",
                                selected
                                  ? getTeeBoxBadgeClasses(teeBox.color ?? "")
                                  : "border-border bg-card text-foreground hover:bg-muted",
                              )}
                            >
                              {teeBox.name}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
            </div>
          );
        })()}
      </AppFormDialog>

      <AppDetailDialog
        open={Boolean(activeScorecardId)}
        onOpenChange={(open) => {
          if (!open) setActiveScorecardId(null);
        }}
        title="Scorecard details"
        sections={detailSections}
        size="xl"
        actions={
          activeScorecardId && canManage && (
            <AppDialogActionButton
              variant="secondary"
              loading={deleteScorecardMutation.isPending}
              onClick={() => handleDeleteScorecard(activeScorecardId)}
            >
              Delete scorecard
            </AppDialogActionButton>
          )
        }
      />
      <AppFormDialog
        as="sheet"
        open={Boolean(teeBoxDialog)}
        onOpenChange={(open) => {
          if (!open) setTeeBoxDialog(null);
        }}
        title={teeBoxDialog?.mode === "edit" ? "Update tee box" : "Create tee box"}
        onSubmit={handleTeeBoxSubmit}
        submitLabel={teeBoxDialog?.mode === "edit" ? "Save changes" : "Create tee box"}
        isSubmitting={createTeeBoxMutation.isPending || updateTeeBoxMutation.isPending}
        contentClassName="pb-8"
      >
        {(() => {
          const isTeeBoxLoading = createTeeBoxMutation.isPending || updateTeeBoxMutation.isPending;
          return (
            <div className="grid gap-3">
              <Field label="Name">
                <Input
                  value={teeBoxForm.name}
                  onChange={(event) => setTeeBoxForm((prev) => ({ ...prev, name: event.target.value }))}
                  placeholder="Championship"
                  disabled={isTeeBoxLoading}
                />
              </Field>
              <Field label="Color or label">
                <Input
                  value={teeBoxForm.color}
                  onChange={(event) => setTeeBoxForm((prev) => ({ ...prev, color: event.target.value }))}
                  placeholder="Blue"
                  disabled={isTeeBoxLoading}
                />
              </Field>
              <div className="grid gap-3 md:grid-cols-2">
                <Field label="Course rating">
                  <Input
                    type="number"
                    step="0.1"
                    value={teeBoxForm.courseRating}
                    onChange={(event) =>
                      setTeeBoxForm((prev) => ({ ...prev, courseRating: event.target.value }))
                    }
                    disabled={isTeeBoxLoading}
                  />
                </Field>
                <Field label="Slope rating">
                  <Input
                    type="number"
                    step="1"
                    value={teeBoxForm.slopeRating}
                    onChange={(event) =>
                      setTeeBoxForm((prev) => ({ ...prev, slopeRating: event.target.value }))
                    }
                    disabled={isTeeBoxLoading}
                  />
                </Field>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <label className="flex items-center gap-2 text-sm text-foreground">
                  <Checkbox
                    checked={teeBoxForm.isDefault}
                    onCheckedChange={(checked) =>
                      setTeeBoxForm((prev) => ({ ...prev, isDefault: Boolean(checked) }))
                    }
                    disabled={isTeeBoxLoading}
                  />
                  <span>Default tee box</span>
                </label>
                <label className="flex items-center gap-2 text-sm text-foreground">
                  <Checkbox
                    checked={teeBoxForm.isActive}
                    onCheckedChange={(checked) =>
                      setTeeBoxForm((prev) => ({ ...prev, isActive: Boolean(checked) }))
                    }
                    disabled={isTeeBoxLoading}
                  />
                  <span>Active</span>
                </label>
              </div>
          <div className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-3 py-2">
              <p className="text-sm font-semibold text-foreground">Hole yardages (meters)</p>
              <p className="text-xs text-muted-foreground">Leave blank if the tee box skips a hole.</p>
            </div>
            {holes.length === 0 ? (
              <p className="px-3 py-4 text-sm text-muted-foreground">
                Create holes first to record tee box yardages.
              </p>
            ) : (
              <div className="grid max-h-[320px] gap-3 overflow-y-auto px-3 py-3 md:grid-cols-2">
                {holes.map((hole) => (
                  <label key={hole.id} className="flex flex-col text-xs font-semibold text-foreground">
                    Hole {hole.holeNumber ?? "—"}
                    <Input
                      type="number"
                      min="0"
                      step="1"
                      value={teeBoxForm.holeMeters[hole.id] ?? ""}
                      onChange={(event) =>
                        setTeeBoxForm((prev) => ({
                          ...prev,
                          holeMeters: { ...prev.holeMeters, [hole.id]: event.target.value },
                        }))
                      }
                      placeholder="Meters"
                      className="mt-1 text-sm"
                      disabled={isTeeBoxLoading}
                    />
                  </label>
                ))}
              </div>
            )}
          </div>
            </div>
          );
        })()}
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={Boolean(holeDialog)}
        onOpenChange={(open) => {
          if (!open) setHoleDialog(null);
        }}
        title={holeDialog?.mode === "edit" ? "Update hole" : "Create hole"}
        onSubmit={handleHoleSubmit}
        submitLabel={holeDialog?.mode === "edit" ? "Save changes" : "Create hole"}
        isSubmitting={createHoleMutation.isPending || updateHoleMutation.isPending}
        contentClassName="pb-8"
      >
        {(() => {
          const isHoleLoading = createHoleMutation.isPending || updateHoleMutation.isPending;
          return (
            <div className="grid gap-3">
              <Field label="Name">
                <Input
                  value={holeForm.name}
                  onChange={(event) => setHoleForm((prev) => ({ ...prev, name: event.target.value }))}
                  placeholder="Hole 1"
                  disabled={isHoleLoading}
                />
              </Field>
              <Field label="Description">
                <Input
                  value={holeForm.description}
                  onChange={(event) =>
                    setHoleForm((prev) => ({ ...prev, description: event.target.value }))
                  }
                  placeholder="Optional notes"
                  disabled={isHoleLoading}
                />
              </Field>
              <div className="grid gap-3 md:grid-cols-2">
                <Field label="Hole number">
                  <Input
                    type="number"
                    min="1"
                    value={holeForm.holeNumber}
                    onChange={(event) =>
                      setHoleForm((prev) => ({ ...prev, holeNumber: event.target.value }))
                    }
                    disabled={isHoleLoading}
                  />
                </Field>
                <Field label="Par">
                  <Input
                    type="number"
                    min="3"
                    max="7"
                    value={holeForm.par}
                    onChange={(event) => setHoleForm((prev) => ({ ...prev, par: event.target.value }))}
                    disabled={isHoleLoading}
                  />
                </Field>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                <Field label="Stroke index">
                  <Input
                    type="number"
                    min="1"
                    max="18"
                    value={holeForm.strokeIndex}
                    onChange={(event) =>
                      setHoleForm((prev) => ({ ...prev, strokeIndex: event.target.value }))
                    }
                    disabled={isHoleLoading}
                  />
                </Field>
                <Field label="Meters">
                  <Input
                    type="number"
                    min="0"
                    value={holeForm.yardage}
                    onChange={(event) =>
                      setHoleForm((prev) => ({ ...prev, yardage: event.target.value }))
                    }
                    disabled={isHoleLoading}
                  />
                </Field>
              </div>
              <label className="flex items-center gap-2 text-sm text-foreground">
                <Checkbox
                  checked={holeForm.isActive}
                  onCheckedChange={(checked) => setHoleForm((prev) => ({ ...prev, isActive: Boolean(checked) }))}
                  disabled={isHoleLoading}
                />
                <span>Active</span>
              </label>
            </div>
          );
        })()}
      </AppFormDialog>
    </div>
  );
}

type FieldProps = {
  label: string;
  children: ReactNode;
};

function Field({ label, children }: FieldProps) {
  return (
    <div className="grid gap-2">
      <Label className="text-xs font-semibold text-foreground">
        {label}
      </Label>
      {children}
    </div>
  );
}


function parseNumberInput(value: string): number | undefined {
  if (!value || value.trim().length === 0) return undefined;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

function getHolesForType(type: string, holes: Hole[]): Hole[] {
  const sorted = [...holes].sort((a, b) => {
    const aNumber = a.holeNumber ?? Number.MAX_SAFE_INTEGER;
    const bNumber = b.holeNumber ?? Number.MAX_SAFE_INTEGER;
    return aNumber - bNumber;
  });

  if (type === "front_9") {
    return sorted.filter((hole) => (hole.holeNumber ?? 0) <= 9).slice(0, 9);
  }
  if (type === "back_9") {
    return sorted
      .filter((hole) => (hole.holeNumber ?? 0) > 9)
      .slice(0, 9);
  }
  return sorted;
}

function getTeeBoxBadgeClasses(color: string) {
  const normalized = color.trim().toLowerCase();
  if (normalized.includes("blue") || normalized.includes("champ")) {
    return "border-blue-200 bg-blue-50 text-blue-700";
  }
  if (normalized.includes("yellow") || normalized.includes("gent")) {
    return "border-amber-200 bg-amber-50 text-amber-700";
  }
  if (normalized.includes("red") || normalized.includes("lady")) {
    return "border-red-200 bg-red-100 text-red-700";
  }
  if (normalized.includes("green")) {
    return "border-emerald-200 bg-emerald-50 text-primary";
  }
  return "border-border bg-muted text-foreground";
}

