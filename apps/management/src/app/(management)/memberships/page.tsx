"use client";

import { FilterMenu, PageTitle, SearchBox, SortMenu, TabNav } from "@/components/ops/page-kit";
import { useUrlNumber, useUrlState } from "@/hooks/use-url-state";
import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactElement,
} from "react";
import { useMe } from "@/hooks/use-me";
import { toast } from "sonner";

import { AppDataTable } from "@/components/ui/app-table";
import type { ColumnDef } from "@tanstack/react-table";
import {
  AppDetailDialog,
  AppDialogActionButton,
  AppDialogClose,
  AppFormDialog,
} from "@/components/ui/app-dialog";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { X, Download, Plus, Trash2 } from "lucide-react";
import type {
  CreateMembershipPlanRequest,
  MembershipAccount,
  MembershipPlan,
  CreateManualMembershipRequest,
  UpdateMembershipAccountRequest,
} from "@/api/schemas/membership.schema";
import type {
  ActiveTab,
  DialogMode,
  PlanFormState,
  MemberFormState,
  UpdateMembershipFormState,
  ExportFilterState,
} from "./types";
import {
  INITIAL_PLAN_FORM,
  INITIAL_MEMBER_FORM,
  INITIAL_MEMBERSHIP_ENTRY,
  INITIAL_DELETE_MEMBER_OPTIONS,
  INITIAL_DELETE_PLAN_OPTIONS,
  INITIAL_UPDATE_MEMBERSHIP_FORM,
  INITIAL_EXPORT_FILTER,
} from "./constants";
import { getAccountId, getMemberNameParts, formatDate, formatCurrency, renderRecordList, parseMapText } from "./utils";
import { SubscriptionCheckoutSheet } from "./components/SubscriptionCheckoutSheet";
import { MemberDetailsDialog } from "./components/MemberDetailsDialog";
import { useMemberTableColumns } from "./components/MemberTableColumns";
import { usePlanTableColumns } from "./components/PlanTableColumns";
import { PlanFeesEditor } from "./components/PlanFeesEditor";
import { RenewalSettingsCard } from "./components/RenewalSettingsCard";
import { StatusBadge } from "./components/StatusBadge";
import { MemberRequestsPanel } from "./MemberRequestsPanel";
import { InfoGrid } from "./components/InfoGrid";
import { FormField, TextareaField, CheckboxField, SelectField } from "@/components/ui/form-fields";
import { FormSection } from "@/components/ui/form-section";
import { MultiSelect } from "@/components/ui/multi-select";
import {
  useCancelMembership,
  useCreateMembershipPlan,
  useCreateManualMembership,
  useDeleteMembershipAccount,
  useDeleteMembershipPlan,
  useGenerateMembersReport,
  useMembershipAccount,
  useMembershipAccounts,
  useMembershipPlans,
  useUpdateMembershipAccount,
  useDeleteMembershipHistory,
  useUploadMembershipForm,
  useImportMemberships,
  useExtractHandicaps,
  useBulkRemoveMembership,
  useMemberChangeRequests,
} from "@/hooks/api/use-memberships";
import { getErrorMessage } from "@/lib/errors";
import { PAGINATION, TIMING, VALIDATION, UPLOAD_PROGRESS, MEMBERSHIP_STATUS } from "@/constants";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useCanManage } from "@/hooks/use-access";



/** Years a membership can be filtered by: 2022 (the club's records start) to next year. */
const MEMBERSHIP_YEARS = Array.from({ length: new Date().getFullYear() + 2 - 2022 }, (_, i) => new Date().getFullYear() + 1 - i);

type MemberSortKey = "name" | "first_name" | "membership_id" | "plan" | "status" | "joined";

const MEMBER_SORTS = [
  { label: "Name A–Z", value: "name_asc" },
  { label: "Name Z–A", value: "name_desc" },
  { label: "First name A–Z", value: "first_name_asc" },
  { label: "Membership ID", value: "membership_id_asc" },
  { label: "Plan", value: "plan_asc" },
  { label: "Status (active first)", value: "status_asc" },
  { label: "Newest first", value: "joined_desc" },
  { label: "Oldest first", value: "joined_asc" },
];

export default function MembershipsPage(): ReactElement {
  return (
    <Suspense fallback={null}>
      <MembershipsPageContent />
    </Suspense>
  );
}


function MembershipsPageContent(): ReactElement {
  const canManage = useCanManage("memberships");
  const [checkoutMember, setCheckoutMember] = useState<MembershipAccount | null>(null);
  const { account } = useMe();
  const isAdmin = account?.accountType?.toLowerCase() === "admin";
  const [activeTab, setActiveTab] = useUrlState<ActiveTab>("tab", "members", ["members", "plans", "requests"]);
  const [planSearch, setPlanSearch] = useUrlState("planQ", "");
  const [planFilter, setPlanFilter] = useUrlState("plan", "all");
  const [memberSearch, setMemberSearch] = useUrlState("q", "");
  const [yearFilter, setYearFilter] = useUrlState("year", "");
  const [statusParam, setStatusParam] = useUrlState("status", "");
  const [memberPlan, setMemberPlan] = useUrlState("mplan", "");
  const [memberSort, setMemberSort] = useUrlState("sort", "name_asc");
  const statusFilter = statusParam || undefined;
  const setStatusFilter = useCallback((value: string | undefined) => setStatusParam(value ?? ""), [setStatusParam]);
  const [page, setPage] = useUrlNumber("page", PAGINATION.DEFAULT_PAGE);
  const [pageSize, setPageSize] = useUrlNumber("size", PAGINATION.DEFAULT_PAGE_SIZE);
  const [dialogMode, setDialogMode] = useState<DialogMode>(null);
  const [selectedPlan, setSelectedPlan] = useState<MembershipPlan | null>(null);
  const [selectedAccount, setSelectedAccount] = useState<MembershipAccount | null>(null);
  const [planForm, setPlanForm] = useState<PlanFormState>(INITIAL_PLAN_FORM);
  const [memberForm, setMemberForm] = useState<MemberFormState>(INITIAL_MEMBER_FORM);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [excelDialogOpen, setExcelDialogOpen] = useState(false);
  const [excelFile, setExcelFile] = useState<File | null>(null);
  const [handicapFile, setHandicapFile] = useState<File | null>(null);
  const [importHandicaps, setImportHandicaps] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [deleteMemberDialogOpen, setDeleteMemberDialogOpen] = useState(false);
  const [deleteMemberOptions, setDeleteMemberOptions] = useState(INITIAL_DELETE_MEMBER_OPTIONS);
  const [deletePlanDialogOpen, setDeletePlanDialogOpen] = useState(false);
  const [deletePlanOptions, setDeletePlanOptions] = useState(INITIAL_DELETE_PLAN_OPTIONS);
  const [updateMembershipDialogOpen, setUpdateMembershipDialogOpen] = useState(false);
  const [updateMembershipForm, setUpdateMembershipForm] = useState<UpdateMembershipFormState>(INITIAL_UPDATE_MEMBERSHIP_FORM);
  const [exportDialogOpen, setExportDialogOpen] = useState(false);
  const [exportFilters, setExportFilters] = useState<ExportFilterState>(INITIAL_EXPORT_FILTER);
  const [deleteHistoryDialogOpen, setDeleteHistoryDialogOpen] = useState(false);
  const [selectedYears, setSelectedYears] = useState<number[]>([]);

  // Everyone on this page needs the plans: Add member / update membership
  // pick one (only the Plans tab itself is admin-only).
  const plansQuery = useMembershipPlans({
    isActive: planFilter === "active" ? true : planFilter === "inactive" ? false : undefined,
  });
  
  // Use accounts API with query parameter when searching
  const accountsQuery = useMembershipAccounts({
    page,
    page_size: pageSize,
    year: yearFilter || undefined,
    ...(statusFilter ? { status: statusFilter } : {}),
    ...(memberPlan ? { plan_id: memberPlan } : {}),
    sort_by: memberSort.replace(/_(asc|desc)$/, "") as MemberSortKey,
    sort_dir: memberSort.endsWith("_desc") ? "desc" : "asc",
    ...(memberSearch && memberSearch.trim().length > 0 ? { query: memberSearch.trim() } : {}),
  });
  
  const cancelMembershipMutation = useCancelMembership();
  const createManualMembershipMutation = useCreateManualMembership();
  const deleteMembershipAccountMutation = useDeleteMembershipAccount();
  const deleteMembershipPlanMutation = useDeleteMembershipPlan();
  const updateMembershipAccountMutation = useUpdateMembershipAccount();
  const deleteMembershipHistoryMutation = useDeleteMembershipHistory();
  const generateReportMutation = useGenerateMembersReport();
  const plans = useMemo(() => plansQuery.data?.items ?? [], [plansQuery.data?.items]);
  
  // Use accounts query results
  const memberAccounts = useMemo(() => {
    return accountsQuery.data?.items ?? [];
  }, [accountsQuery.data?.items]);
  const totalMembers = accountsQuery.data?.total ?? memberAccounts.length;
  const currentPage = accountsQuery.data?.page ?? page;
  const currentPageSize = accountsQuery.data?.pageSize ?? pageSize;
  const pageSizeOptions = [...PAGINATION.PAGE_SIZE_OPTIONS];
  const prevDialogMode = useRef(dialogMode);
  useEffect(() => {
    if (dialogMode === "create-plan" && prevDialogMode.current !== "create-plan") {
       
      setPlanForm(INITIAL_PLAN_FORM);
      prevDialogMode.current = dialogMode;
    }
  }, [dialogMode]);

  useEffect(() => {
    if (dialogMode !== "add-member") {
       
      setMemberForm(INITIAL_MEMBER_FORM);
    }
  }, [dialogMode]);


  useEffect(() => {
     
    setCancelDialogOpen(false);
     
    setCancelReason("");
  }, [selectedAccount?.id]);

  useEffect(() => {
    if (
      dialogMode === "add-member" &&
      plans.length > 0 &&
      !memberForm.membershipPlanId
    ) {
       
      setMemberForm((prev) => ({ ...prev, membershipPlanId: plans[0].id }));
    }
  }, [dialogMode, plans, memberForm.membershipPlanId]);

  const prevDeleteMemberDialogOpen = useRef(deleteMemberDialogOpen);
  useEffect(() => {
    if (prevDeleteMemberDialogOpen.current && !deleteMemberDialogOpen) {
       
      setDeleteMemberOptions(INITIAL_DELETE_MEMBER_OPTIONS);
    }
    prevDeleteMemberDialogOpen.current = deleteMemberDialogOpen;
  }, [deleteMemberDialogOpen]);

  const prevDeletePlanDialogOpen = useRef(deletePlanDialogOpen);
  useEffect(() => {
    if (prevDeletePlanDialogOpen.current && !deletePlanDialogOpen) {
       
      setDeletePlanOptions(INITIAL_DELETE_PLAN_OPTIONS);
    }
    prevDeletePlanDialogOpen.current = deletePlanDialogOpen;
  }, [deletePlanDialogOpen]);


  const filteredPlans = useMemo(() => {
    if (!planSearch) return plans;
    const value = planSearch.toLowerCase();
    return plans.filter((plan) => {
      const name = plan.planName?.toLowerCase() ?? "";
      const type = plan.membershipType?.toLowerCase() ?? "";
      return name.includes(value) || type.includes(value);
    });
  }, [plans, planSearch]);

  // The server filters by status / year / plan and sorts, so pages and totals stay right.
  const filteredMembers = memberAccounts;

  const createPlanMutation = useCreateMembershipPlan();
  const uploadFormMutation = useUploadMembershipForm();
  const importExcelMutation = useImportMemberships("excel", (progress) => {
    setUploadProgress(progress);
  });
  const extractHandicapsMutation = useExtractHandicaps();
  const planColumns = usePlanTableColumns({
    onPlanSelect: setSelectedPlan,
    onDialogModeChange: setDialogMode,
  });

  const memberColumns = useMemberTableColumns({
    onMemberSelect: setSelectedAccount,
    onDialogModeChange: setDialogMode,
    onUpdateClick: (account) => {
      setSelectedAccount(account);
      // Populate immediately from selected row data (no waiting for query)
      populateUpdateForm(account);
      setUpdateMembershipDialogOpen(true);
    },
    onCancelClick: (account) => {
      setSelectedAccount(account);
      setCancelDialogOpen(true);
    },
    onDeleteHistoryClick: (account) => {
      setSelectedAccount(account);
      setSelectedYears([]);
      setDeleteHistoryDialogOpen(true);
    },
    onDeleteMemberClick: (account) => {
      setSelectedAccount(account);
      setDeleteMemberDialogOpen(true);
    },
    plansLoading: plansQuery.isLoading,
    plansCount: plans.length,
  });

  // Bulk selection: picked rows, or "every member matching the current
  // search/filters" (valid only while those filters stay the same).
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());
  const filterKey = JSON.stringify({ memberSearch: memberSearch.trim(), statusFilter, yearFilter, memberPlan, memberSort });
  const [allMatchingFor, setAllMatchingFor] = useState<string | null>(null);
  const allMatching = allMatchingFor === filterKey;
  const [bulkDialogOpen, setBulkDialogOpen] = useState(false);
  const [bulkConfirmText, setBulkConfirmText] = useState("");
  const bulkRemoveMutation = useBulkRemoveMembership();
  // Rows are membership records; the person is accountId.
  const personId = (m: MembershipAccount) => m.accountId ?? undefined;
  const pageIds = filteredMembers.map(personId).filter((id): id is string => Boolean(id));
  const pageAllSelected = pageIds.length > 0 && pageIds.every((id) => selectedIds.has(id));
  const selectedCount = allMatching ? totalMembers : selectedIds.size;
  const clearSelection = () => {
    setSelectedIds(new Set());
    setAllMatchingFor(null);
  };
  const toggleId = (id: string, on: boolean) =>
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  const selectColumn: ColumnDef<MembershipAccount, unknown> = {
    id: "select",
    header: () => (
      <div onClick={(e) => e.stopPropagation()}>
        <Checkbox
          aria-label="Select all members on this page"
          checked={allMatching || pageAllSelected}
          onCheckedChange={(on) => {
            setAllMatchingFor(null);
            setSelectedIds((prev) => {
              const next = new Set(prev);
              for (const id of pageIds) {
                if (on) next.add(id);
                else next.delete(id);
              }
              return next;
            });
          }}
        />
      </div>
    ),
    cell: ({ row }) => {
      const id = personId(row.original);
      return (
        <div onClick={(e) => e.stopPropagation()}>
          <Checkbox
            aria-label="Select member"
            checked={allMatching || (id ? selectedIds.has(id) : false)}
            disabled={!id || allMatching}
            onCheckedChange={(on) => id && toggleId(id, on === true)}
          />
        </div>
      );
    },
    enableSorting: false,
  };
  const memberColumnsWithSelect = isAdmin ? [selectColumn, ...memberColumns] : memberColumns;

  const handleBulkRemove = async () => {
    if (selectedCount > 50 && bulkConfirmText.trim().toUpperCase() !== "REMOVE") {
      toast.error("Type REMOVE to confirm");
      return;
    }
    try {
      const result = await bulkRemoveMutation.mutateAsync(
        allMatching
          ? {
              all_matching: true,
              filters: {
                year: yearFilter || undefined,
                status: statusFilter && statusFilter !== "all" ? statusFilter : undefined,
                query: memberSearch.trim() || undefined,
              },
            }
          : { account_ids: [...selectedIds] },
      );
      toast.success(result.message ?? `Removed membership from ${result.members} members`);
      clearSelection();
      setBulkDialogOpen(false);
      setBulkConfirmText("");
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, "Couldn't remove the memberships"));
    }
  };

  const selectedAccountId = selectedAccount ? getAccountId(selectedAccount) : undefined;
  
  // Enable query when viewing member detail or when update dialog is open
  const memberDetailQuery = useMembershipAccount(
    (dialogMode === "member-detail" || updateMembershipDialogOpen) && selectedAccountId ? selectedAccountId : undefined,
  );

  // Compute memberDetail using the same logic as memberDetailSections
  // This ensures both the detail dialog and update dialog use the same data source
  const memberDetail = selectedAccount ? memberDetailQuery.data ?? selectedAccount : null;

  // Helper function to populate update form from member detail
  const editableStatus = (value: string | null | undefined) =>
    MEMBERSHIP_STATUS.find(({ value: option }) => option === value?.trim().toLowerCase())?.value ?? "";

  const populateUpdateForm = (detail: typeof memberDetail) => {
    if (!detail) return;
    const derivedYear =
      detail.startDate ? new Date(detail.startDate).getFullYear().toString() : new Date().getFullYear().toString();

    const statusForYear =
      (detail.membershipStatus && derivedYear in detail.membershipStatus
        ? detail.membershipStatus[derivedYear]
        : undefined) ?? detail.status;

    const planId =
      detail.planId ??
      (detail as unknown as { membershipPlanId?: string | null }).membershipPlanId ??
      "";

    setUpdateMembershipForm({
      year: derivedYear,
      status: editableStatus(statusForYear),
      membership_plan_id: planId,
      auto_renewal: detail.autoRenewal ?? false,
      form_url: detail.formUrl || "",
      paystack_subscription_code: detail.paystackSubscriptionCode ?? "",
      account: {
        first_name: detail.firstName || "",
        last_name: detail.lastName || "",
        middle_name: detail.middleName ?? null,
        email: detail.email ?? null,
        phone_number: detail.phoneNumber ?? null,
        gender: detail.gender || "",
        title: detail.title ?? null,
        address: (detail as { address?: string }).address ?? null,
        date_of_birth: detail.dateOfBirth ?? null,
        profile_image_url: detail.profileImageUrl ?? null,
        is_active: detail.isActive ?? true,
        is_verified: detail.isVerified ?? true,
      },
    });
  };

  const planDetailSections = useMemo(() => {
    if (!selectedPlan) return [];
    return [
      {
        title: "Plan summary",
        content: (
          <InfoGrid
            rows={[
              { label: "Plan name", value: selectedPlan.planName },
              {
                label: "Membership type",
                value: selectedPlan.membershipType?.toUpperCase() ?? "—",
              },
              {
                label: "Duration",
                value: selectedPlan.durationMonths
                  ? `${selectedPlan.durationMonths} months`
                  : "—",
              },
              {
                label: "Created",
                value: formatDate(selectedPlan.createdAt, "PPP p"),
              },
              {
                label: "Updated",
                value: formatDate(selectedPlan.updatedAt, "PPP p"),
              },
            ]}
          />
        ),
        accent: true,
      },
      {
        title: "Description",
        content: (
          <p className="rounded-md border border-border bg-card px-3 py-3 text-sm text-foreground">
            {selectedPlan.description?.trim() ? selectedPlan.description : "No description provided."}
          </p>
        ),
      },
      {
        title: "Pricing",
        content: (
          <InfoGrid
            rows={[
              {
                label: "One-time membership fee",
                value: formatCurrency(selectedPlan.finalPrice ?? selectedPlan.basePrice),
              },
              {
                label: "Annual subscription",
                value: selectedPlan.recurringFee != null ? formatCurrency(selectedPlan.recurringFee) : "None (renewal unavailable)",
              },
              {
                label: "Discount",
                value:
                  typeof selectedPlan.discountPercentage === "number"
                    ? `${selectedPlan.discountPercentage}%`
                    : "—",
              },
              {
                label: "Active",
                value: (
                  <StatusBadge
                    status={selectedPlan.isActive ? "active" : "inactive"}
                  />
                ),
              },
            ]}
          />
        ),
      },
      ...(canManage
        ? [
            {
              title: "Edit fees",
              content: <PlanFeesEditor key={selectedPlan.id} plan={selectedPlan} />,
            },
          ]
        : []),
      {
        title: "Benefits",
        content: renderRecordList(selectedPlan.benefits),
      },
      {
        title: "Restrictions",
        content: renderRecordList(selectedPlan.restrictions),
      },
    ];
  }, [selectedPlan, canManage]);


const handleDeleteMemberSubmit = (event: React.FormEvent<HTMLFormElement>) => {
  event.preventDefault();
  
  if (!selectedAccount) {
    toast.error("No member selected");
    return;
  }
  

  deleteMembershipAccountMutation.mutate(
    {
      id: selectedAccount?.accountId ?? '',
      params: deleteMemberOptions,
    },
    {
      onSuccess: (response) => {
        toast.success(
          (response && "message" in response && typeof response.message === "string"
            ? response.message
            : "Member deleted"),
        );
        setDeleteMemberDialogOpen(false);
        setDialogMode(null);
        setSelectedAccount(null);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to delete member"));
      },
    },
  );
};

const handleDeletePlanSubmit = (event: React.FormEvent<HTMLFormElement>) => {
  event.preventDefault();
  const planId = selectedPlan?.id;
  if (!planId) {
    toast.error("Unable to determine membership plan ID");
    return;
  }

  deleteMembershipPlanMutation.mutate(
    {
      planId,
      params: deletePlanOptions,
    },
    {
      onSuccess: (response) => {
        toast.success(
          (response && "message" in response && typeof response.message === "string"
            ? response.message
            : "Membership plan deleted"),
        );
        setDeletePlanDialogOpen(false);
        setDialogMode(null);
        setSelectedPlan(null);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to delete membership plan"));
      },
    },
  );
};

const handleDeleteHistorySubmit = (event: React.FormEvent<HTMLFormElement>) => {
  event.preventDefault();
  
  if (!memberDetail?.id) {
    toast.error("No membership account selected");
    return;
  }

  if (selectedYears.length === 0) {
    toast.error("Select at least one year");
    return;
  }

  deleteMembershipHistoryMutation.mutate(
    {
      id: memberDetail.id,
      data: { years: selectedYears },
      year: updateMembershipForm.year || undefined,
    },
    {
      onSuccess: (response) => {
        const message = response && typeof response === "object" && response !== null && "message" in response && typeof response.message === "string"
          ? response.message
          : `Deleted membership history for ${selectedYears.length} year(s)`;
        toast.success(message);
        setDeleteHistoryDialogOpen(false);
        setSelectedYears([]);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to delete membership history"));
      },
    },
  );
};

  const handlePlanSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const payload: CreateMembershipPlanRequest = {
      membershipType: planForm.membershipType,
      planName: planForm.planName,
      durationMonths: Number.parseInt(planForm.durationMonths, 10) || VALIDATION.DEFAULT_DURATION_MONTHS,
      description: planForm.description || undefined,
      basePrice: Number.parseFloat(planForm.basePrice) || 0,
      recurringFee: planForm.recurringFee ? Number.parseFloat(planForm.recurringFee) || 0 : undefined,
      discountPercentage: planForm.discountPercentage
        ? Number.parseFloat(planForm.discountPercentage)
        : undefined,
      benefits: parseMapText(planForm.benefits),
      restrictions: parseMapText(planForm.restrictions),
      isActive: planForm.isActive,
    };

    createPlanMutation.mutate(payload, {
      onSuccess: () => {
        toast.success("Membership plan created");
        setDialogMode(null);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to create plan"));
      },
    });
  };

  const handleMemberSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const isUuid = (value: string) =>
      /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
        value
      );

    const isValidUrl = (value: string) => {
      try {
        const parsed = new URL(value);
        void parsed;
        return true;
      } catch {
        return false;
      }
    };

    if (!memberForm.membershipPlanId) {
      toast.error("Select a membership plan");
      return;
    }

    if (!isUuid(memberForm.membershipPlanId)) {
      toast.error("Select a valid membership plan");
      return;
    }

    if (!memberForm.firstName.trim() || !memberForm.lastName.trim()) {
      toast.error("Provide the member's first and last name");
      return;
    }

    const email = memberForm.email.trim();
    const handicapValue = memberForm.handicap.trim();
    const profileImageUrl = memberForm.profileImageUrl.trim();
    const address = memberForm.address.trim();

    if (profileImageUrl && !isValidUrl(profileImageUrl)) {
      toast.error("Profile image URL must be a valid URL (include https://)");
      return;
    }

    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      toast.error("Email must be a valid email address");
      return;
    }

    // Validate memberships array
    if (memberForm.memberships.length === 0) {
      toast.error("Add at least one membership entry");
      return;
    }

    const validatedMemberships = memberForm.memberships
      .map((membership) => {
        if (!membership.start_date || !membership.status) {
          return null;
        }
        return {
          start_date: membership.start_date,
          status: membership.status,
        };
      })
      .filter((entry): entry is NonNullable<typeof entry> => entry !== null);

    if (validatedMemberships.length === 0) {
      toast.error("All membership entries must have start date and status");
      return;
    }

    let handicap: number | undefined;
    if (handicapValue) {
      const parsed = Number.parseFloat(handicapValue);
      if (Number.isNaN(parsed)) {
        toast.error("Handicap must be a number");
        return;
      }
      handicap = parsed;
    }

    const payload = {
      first_name: memberForm.firstName.trim(),
      last_name: memberForm.lastName.trim(),
      middle_name: memberForm.middleName.trim() || null,
      email: email || null,
      phone_number: memberForm.phoneNumber.trim() || null,
      gender: memberForm.gender || null,
      title: memberForm.title.trim() || null,
      address: address || null,
      date_of_birth: memberForm.dateOfBirth || null,
      profile_image_url: profileImageUrl || null,
      handicap: handicap ?? null,
      membership_plan_id: memberForm.membershipPlanId,
      memberships: validatedMemberships,
    } as CreateManualMembershipRequest;

    createManualMembershipMutation.mutate(payload, {
      onSuccess: () => {
        toast.success("Member added");
        setDialogMode(null);
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to add member manually"));
      },
    });
  };

  const handleUploadForm = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    uploadFormMutation.mutate(file, {
      onSuccess: () => {
        toast.success("Membership form uploaded");
      },
      onError: (error: unknown) => {
        toast.error(getErrorMessage(error, "Unable to upload form"));
      },
    });
  };

  const handlePageSizeChange = (size: number) => {
    setPageSize(size >= PAGINATION.MIN_PAGE_SIZE ? size : PAGINATION.DEFAULT_PAGE_SIZE);
    setPage(1);
  };


  const handleExportMembers = async (filters?: ExportFilterState) => {
    try {
      const exportParams = filters || exportFilters;
      const params: {
        format: "pdf" | "excel" | "json";
        sortBy?: "first_name" | "tybid" | "last_name" | "membership_plan";
        sortOrder: "asc" | "desc";
        title?: string;
        useNa: boolean;
        excludeInitials: boolean;
        status?: "active" | "expired" | "cancelled";
        list_year?: string;
        list_status?: string;
        list_plan_id?: string;
        list_query?: string;
        list_sort_by?: string;
        list_sort_dir?: "asc" | "desc";
        excludeMembers?: string;
        excludeFields?: string;
        emptyStatusText?: string;
        textAlign?: "center" | "left" | "right";
      } = {
        format: exportParams.format,
        sortBy: exportParams.sortBy,
        sortOrder: exportParams.sortOrder,
        title: exportParams.title,
        useNa: exportParams.useNa,
        excludeInitials: exportParams.excludeInitials,
        // Exactly the members (and order) the page is showing.
        list_year: yearFilter || undefined,
        list_status: statusFilter || undefined,
        list_plan_id: memberPlan || undefined,
        list_query: memberSearch.trim() || undefined,
        list_sort_by: memberSort.replace(/_(asc|desc)$/, ""),
        list_sort_dir: memberSort.endsWith("_desc") ? "desc" : "asc",
      };
      if (exportParams.excludeMembers.length > 0) {
        params.excludeMembers = exportParams.excludeMembers.join(",");
      }
      if (exportParams.excludeFields.length > 0) {
        params.excludeFields = exportParams.excludeFields.join(",");
      }
      if (exportParams.emptyStatusText.trim()) {
        params.emptyStatusText = exportParams.emptyStatusText.trim();
      }
      if (exportParams.textAlign) {
        params.textAlign = exportParams.textAlign;
      }

      const result = await generateReportMutation.mutateAsync(params);

      // Handle blob response (PDF/Excel)
      if (result instanceof Blob) {
        const blobUrl = URL.createObjectURL(result);
        const documentTitle = exportParams.title || `Members Report - ${new Date().toISOString().split('T')[0]}`;
        
        if (exportParams.format === 'pdf') {
          // For PDFs, open blob URL directly in new tab (user-initiated, won't be blocked)
          // Create a link and click it to avoid pop-up blocker
      const link = document.createElement("a");
          link.href = blobUrl;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.style.display = 'none';
          document.body.appendChild(link);
          link.click();
          setTimeout(() => {
            document.body.removeChild(link);
            // Don't revoke blob URL immediately - let the new tab load it first
            setTimeout(() => URL.revokeObjectURL(blobUrl), TIMING.BLOB_URL_REVOKE_DELAY);
          }, TIMING.LINK_CLEANUP);
          toast.success(`Members report opened in new tab as ${exportParams.format.toUpperCase()}`);
        } else {
          // For Excel, download immediately
          const fileName = `${documentTitle}.${exportParams.format}`;
          const link = document.createElement("a");
          link.href = blobUrl;
      link.download = fileName;
          link.style.display = 'none';
      document.body.appendChild(link);
      link.click();
          setTimeout(() => {
      document.body.removeChild(link);
            URL.revokeObjectURL(blobUrl);
          }, TIMING.BLOB_URL_CLEANUP);
          toast.success(`Members report downloaded as ${exportParams.format.toUpperCase()}`);
        }
        
        // Close dialog after processing
        setExportDialogOpen(false);
        return;
      }

      // Handle JSON response with fileUrl or url
      let fileUrl: string | undefined;
      let fileName: string | undefined;
      let message: string | undefined;

      if (result && typeof result === 'object') {
        // Check for nested data structure: { data: { fileUrl: ..., fileName: ... } }
        if ('data' in result && result.data && typeof result.data === 'object') {
          // The API sends snake_case (file_url / file_name); camelCase kept for older responses.
          const resultData = result.data as { file_url?: string; file_name?: string; fileUrl?: string; fileName?: string; url?: string };
          fileUrl = resultData.file_url ?? resultData.fileUrl ?? resultData.url;
          fileName = resultData.file_name ?? resultData.fileName;
        }
        
        // Check for direct url property: { url: ..., fileName: ... }
        if (!fileUrl && 'url' in result) {
          fileUrl = (result as { url: string }).url;
          fileName = (result as { fileName?: string }).fileName;
        }
        
        // Get message if available
        if ('message' in result) {
          message = (result as { message?: string }).message;
        }
      }

      if (fileUrl) {
        // Generate document title from params or use default
        const documentTitle = exportParams.title || fileName || `Members Report - ${new Date().toISOString().split('T')[0]}`;
        
        if (exportParams.format === 'pdf') {
          // For PDFs, open URL directly in new tab using link click (user-initiated, won't be blocked)
          const link = document.createElement("a");
          link.href = fileUrl;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.style.display = 'none';
          document.body.appendChild(link);
          link.click();
          setTimeout(() => {
            document.body.removeChild(link);
          }, TIMING.LINK_CLEANUP);
          toast.success(message || `Members report opened in new tab as ${exportParams.format.toUpperCase()}`);
        } else {
          // For Excel, download immediately
          const downloadFileName = fileName || `${documentTitle}.${exportParams.format}`;
          const link = document.createElement("a");
          link.href = fileUrl;
          link.download = downloadFileName;
          link.style.display = 'none';
          document.body.appendChild(link);
          link.click();
          setTimeout(() => {
            document.body.removeChild(link);
          }, TIMING.BLOB_URL_CLEANUP);
        toast.success(message || `Members report downloaded as ${exportParams.format.toUpperCase()}`);
      }
        
        // Close dialog after processing
      setExportDialogOpen(false);
      } else {
        toast.error("No download URL found in response");
        // Don't close dialog on error so user can retry
      }
    } catch (error: unknown) {
      toast.error(getErrorMessage(error, "Unable to export members report"));
    }
  };

  // Plans and requests are run by anyone who can manage memberships (admins and managers).
  const displayActiveTab = canManage ? activeTab : "members";
  const hasMemberFilters = Boolean(memberSearch || statusFilter || yearFilter || memberPlan);
  const clearMemberFilters = () => {
    setMemberSearch("");
    setStatusFilter(undefined);
    setYearFilter("");
    setMemberPlan("");
    setPage(1);
  };
  const openMemberAction = (action: "add" | "import") => {
    if (plans.length === 0) {
      toast.error("Create a membership plan first");
      return;
    }
    if (action === "import") setExcelDialogOpen(true);
    else setDialogMode("add-member");
  };
  const pendingRequestsQuery = useMemberChangeRequests({ status: "pending", pageSize: 1 }, { enabled: canManage });

  return (
    <div className="flex flex-col gap-6">
      <PageTitle
        title="Memberships"
        actions={displayActiveTab === "members" ? (
          <>
            <AppDialogActionButton
              variant="secondary"
              disabled={generateReportMutation.isPending || filteredMembers.length === 0}
              onClick={() => setExportDialogOpen(true)}
            >
              <Download className="size-4" />
              {generateReportMutation.isPending ? "Exporting…" : "Export"}
            </AppDialogActionButton>
            {canManage ? (
              <>
                <AppDialogActionButton variant="secondary" onClick={() => openMemberAction("import")}>Import</AppDialogActionButton>
                <AppDialogActionButton variant="primary" onClick={() => openMemberAction("add")}>Add member</AppDialogActionButton>
              </>
            ) : null}
          </>
        ) : null}
      />

      {canManage ? (
        <TabNav
          label="Memberships"
          tabs={[
            { label: "Members", value: "members" },
            { label: "Plans", value: "plans" },
            { label: "Requests", value: "requests", count: pendingRequestsQuery.data?.total || undefined },
          ]}
          value={displayActiveTab}
          onChange={(v) => setActiveTab(v as ActiveTab)}
        />
      ) : null}

      {displayActiveTab === "requests" ? (
        <MemberRequestsPanel canManage={canManage} />
      ) : displayActiveTab === "plans" ? (
        <>
        <RenewalSettingsCard canManage={canManage} />
        <AppDataTable<MembershipPlan>
          data={filteredPlans}
          columns={planColumns}
          isLoading={plansQuery.isLoading}
          selection={{ getRowId: (plan) => plan.id, exportName: "membership-plans" }}
          onRowClick={(plan) => {
            setSelectedPlan(plan);
            setDialogMode("plan-detail");
          }}
          search={{
            label: "Search plans",
            value: planSearch,
            onChange: setPlanSearch,
            placeholder: "Search plans by name or type",
          }}
          filters={
            <SelectField
              label="Status"
              value={planFilter}
              onChange={setPlanFilter}
              options={[
                { label: "All", value: "all" },
                { label: "Active", value: "active" },
                { label: "Inactive", value: "inactive" },
              ]}
            />
          }
          actions={
            <div className="flex flex-wrap items-center gap-2">
              {canManage ? (
                <AppDialogActionButton
                  variant="secondary"
                  onClick={() => fileInputRef.current?.click()}
                >
                  Upload Form
                </AppDialogActionButton>
              ) : null}
              {canManage ? (
                <AppDialogActionButton
                  variant="primary"
                  onClick={() => setDialogMode("create-plan")}
                >
                  New Plan
                </AppDialogActionButton>
              ) : null}
            </div>
          }
          pagination={{
            page: 1,
            pageSize: filteredPlans.length || 1,
            total: filteredPlans.length,
            onPageChange: () => undefined,
            onPageSizeChange: () => undefined,
            label: "Plans",
          }}
          emptyState={{
            title: "No membership plans yet",
          }}
        />
        </>
      ) : (
        <AppDataTable<MembershipAccount>
          data={filteredMembers}
          columns={memberColumnsWithSelect}
          toolbar={
            <div className="space-y-2">
              <div className="grid items-start gap-2 xl:grid-cols-[minmax(14rem,1fr)_minmax(0,2.4fr)]">
                <SearchBox
                  className="w-full sm:w-full"
                  value={memberSearch}
                  onChange={(value) => { setMemberSearch(value); setPage(1); }}
                  placeholder="Name, email or Membership ID"
                />
                <div aria-label="Membership filters" role="group" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <FilterMenu
                    className="w-full min-w-0"
                    label="Status"
                    value={statusFilter || "all"}
                    onChange={(value) => { setStatusFilter(value === "all" ? undefined : value); setPage(1); }}
                    options={[{ label: "All", value: "all" }, ...MEMBERSHIP_STATUS]}
                  />
                  <FilterMenu
                    className="w-full min-w-0"
                    label="Year"
                    value={yearFilter || "all"}
                    onChange={(value) => { setYearFilter(value === "all" ? "" : value); setPage(1); }}
                    options={[{ label: "All", value: "all" }, ...MEMBERSHIP_YEARS.map((year) => ({ label: String(year), value: String(year) }))]}
                  />
                  <FilterMenu
                    className="w-full min-w-0"
                    label="Plan"
                    value={memberPlan || "all"}
                    onChange={(value) => { setMemberPlan(value === "all" ? "" : value); setPage(1); }}
                    options={[{ label: "All", value: "all" }, ...plans.map((plan) => ({ label: plan.planName ?? "Plan", value: String(plan.id) }))]}
                  />
                  <SortMenu
                    className="w-full min-w-0"
                    value={memberSort}
                    onChange={(value) => { setMemberSort(value); setPage(1); }}
                    options={MEMBER_SORTS}
                  />
                </div>
              </div>
              {hasMemberFilters ? (
                <button type="button" className="w-fit text-sm font-medium text-muted-foreground hover:text-foreground" onClick={clearMemberFilters}>
                  Clear filters
                </button>
              ) : null}
              {isAdmin && canManage && selectedCount > 0 ? (
                <div className="flex flex-wrap items-center gap-3 rounded-md border border-primary/20 bg-primary/5 px-3 py-2 text-sm">
                  <span className="font-semibold text-foreground">
                    {allMatching ? `All ${totalMembers} matching members selected` : `${selectedIds.size} selected`}
                  </span>
                  {!allMatching && totalMembers > selectedIds.size ? (
                    <button type="button" className="text-xs font-semibold text-primary hover:underline" onClick={() => setAllMatchingFor(filterKey)}>
                      Select all {totalMembers} members
                    </button>
                  ) : null}
                  <button type="button" className="text-xs font-semibold text-muted-foreground hover:underline" onClick={clearSelection}>
                    Clear
                  </button>
                  <AppDialogActionButton variant="secondary" className="ml-auto" onClick={() => setBulkDialogOpen(true)}>
                    <Trash2 className="size-4" /> Remove membership
                  </AppDialogActionButton>
                </div>
              ) : null}
            </div>
          }
          isLoading={accountsQuery.isLoading}
          onRowClick={(account) => {
            setSelectedAccount(account);
            setDialogMode("member-detail");
          }}
          emptyState={accountsQuery.isError ? {
            title: "Couldn’t load memberships",
            action: <AppDialogActionButton variant="secondary" onClick={() => void accountsQuery.refetch()}>Try again</AppDialogActionButton>,
          } : {
            title: hasMemberFilters ? "No members match these filters" : "No members enrolled",
          }}
          pagination={accountsQuery.data ? {
            page: currentPage,
            pageSize: currentPageSize,
            total: totalMembers,
            onPageChange: (newPage: number) => setPage(newPage),
            onPageSizeChange: handlePageSizeChange,
            pageSizeOptions: pageSizeOptions,
            label: "Members",
            showPageSizeControl: true,
          } : undefined}
        />
      )}

      <input
        ref={fileInputRef}
        type="file"
        accept="application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        className="hidden"
        onChange={handleUploadForm}
      />

      <AppFormDialog
        as="sheet"
        open={dialogMode === "create-plan"}
        onOpenChange={(open) => {
          if (!open) setDialogMode(null);
        }}
        title="Create membership plan"
        onSubmit={handlePlanSubmit}
        submitLabel="Create plan"
        isSubmitting={createPlanMutation.isPending}
        hideFooter
        headerActions={
          <AppDialogClose
            className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-border bg-card text-foreground transition hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
            aria-label="Close dialog"
          >
            <X className="h-4 w-4" aria-hidden />
            <span className="sr-only">Close</span>
          </AppDialogClose>
        }
      >
        <FormSection
          title="Plan details"
        >
          <div className="grid gap-4 md:grid-cols-2">
            <FormField
              label="Plan name"
              value={planForm.planName}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, planName: event.target.value }))
              }
              required
              helperText="Shown to members and staff."
            />
            <SelectField
              label="Membership type"
              value={planForm.membershipType}
              onChange={(value) =>
                setPlanForm((prev) => ({
                  ...prev,
                  membershipType: value as PlanFormState["membershipType"],
                }))
              }
              options={[
                { label: "Individual", value: "individual" },
                { label: "Family", value: "family" },
                { label: "Corporate", value: "corporate" },
                { label: "Junior", value: "junior" },
                { label: "Other", value: "other" },
              ]}
              helperText="Used for filters and reports."
            />
          </div>
        </FormSection>

        <FormSection
          title="Pricing & duration"
        >
          <div className="grid gap-4 md:grid-cols-3">
            <FormField
              label="Duration (months)"
              type="number"
              value={planForm.durationMonths}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, durationMonths: event.target.value }))
              }
              helperText="Sets when memberships on this plan expire."
            />
            <FormField
              label="One-time membership fee"
              type="number"
              value={planForm.basePrice}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, basePrice: event.target.value }))
              }
              helperText="Charged once, when someone first joins (before any discount)."
            />
            <FormField
              label="Annual subscription"
              type="number"
              value={planForm.recurringFee}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, recurringFee: event.target.value }))
              }
              helperText="Charged every year after joining. Default ₦70,000 individual, ₦200,000 family."
            />
            <FormField
              label="Discount (%)"
              type="number"
              value={planForm.discountPercentage}
              onChange={(event) =>
                setPlanForm((prev) => ({
                  ...prev,
                  discountPercentage: event.target.value,
                }))
              }
              helperText="Optional. Taken off the base price."
            />
          </div>
        </FormSection>

        <FormSection
          title="Narrative"
        >
          <div className="grid gap-4">
            <TextareaField
              label="Description"
              value={planForm.description}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, description: event.target.value }))
              }
              helperText="A short summary of the plan."
            />
            <TextareaField
              label="Benefits (key:value per line)"
              value={planForm.benefits}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, benefits: event.target.value }))
              }
              placeholder="unlimited_play:true"
              helperText="One perk per line, e.g. lounge_access:true"
            />
            <TextareaField
              label="Restrictions (key:value per line)"
              value={planForm.restrictions}
              onChange={(event) =>
                setPlanForm((prev) => ({ ...prev, restrictions: event.target.value }))
              }
              placeholder="blackout_dates:[]"
              helperText="Any limits members should know about."
            />
          </div>
        </FormSection>

        <FormSection
          title="Activation"
        >
          <CheckboxField
            label="Plan is active"
            checked={planForm.isActive}
            onChange={(checked) =>
              setPlanForm((prev) => ({ ...prev, isActive: checked }))
            }
          />
        </FormSection>

        <FormSection
          title="Review & publish"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-muted-foreground">
              The plan is available as soon as it&apos;s created.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <AppDialogActionButton
                type="button"
                variant="ghost"
                onClick={() => setDialogMode(null)}
                disabled={createPlanMutation.isPending}
              >
                Cancel
              </AppDialogActionButton>
              <AppDialogActionButton
                type="submit"
                variant="primary"
                loading={createPlanMutation.isPending}
              >
                Create plan
              </AppDialogActionButton>
            </div>
          </div>
        </FormSection>
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        size="xl"
        open={excelDialogOpen}
        onOpenChange={(open) => {
          setExcelDialogOpen(open);
          if (!open) {
            setExcelFile(null);
            setHandicapFile(null);
            setImportHandicaps(false);
            setUploadProgress(0);
          }
        }}
        title="Import memberships (Excel)"
        submitLabel={
          (importExcelMutation.isPending || extractHandicapsMutation.isPending)
            ? uploadProgress < UPLOAD_PROGRESS.PROCESSING_THRESHOLD
              ? `Uploading... ${uploadProgress}%`
              : uploadProgress < UPLOAD_PROGRESS.COMPLETE_THRESHOLD
              ? "Processing..."
              : "Completing..."
            : "Import members"
        }
        isSubmitting={importExcelMutation.isPending || extractHandicapsMutation.isPending}
        onSubmit={(event) => {
          event.preventDefault();
          if (!excelFile && !handicapFile) {
            toast.error("Select at least one file to import");
            return;
          }
          if (importHandicaps && !handicapFile) {
            toast.error("Select a PDF file to import handicaps");
            return;
          }
          
          setUploadProgress(0);
          
          // Track which operations to perform
          const shouldImportMembers = !!excelFile;
          const shouldImportHandicaps = importHandicaps && !!handicapFile;
          
          // Helper to handle completion
          const handleComplete = () => {
            setExcelFile(null);
            setHandicapFile(null);
            setImportHandicaps(false);
            setUploadProgress(0);
            setExcelDialogOpen(false);
          };
          
          // If both operations, run them sequentially
          if (shouldImportMembers && shouldImportHandicaps) {
            importExcelMutation.mutate(
              { file: excelFile! },
              {
                onSuccess: (response) => {
                  const importedCount =
                    response.data?.createdMemberships ??
                    response.data?.imported ??
                    response.data?.total ??
                    0;
                  const successMessage =
                    response.message ?? `Imported ${importedCount} member${importedCount === 1 ? "" : "s"}`;
                  
                  // After members import succeeds, import handicaps
                  extractHandicapsMutation.mutate(handicapFile!, {
                    onSuccess: () => {
                      toast.success(`${successMessage}. Handicaps imported.`);
                      handleComplete();
                    },
                    onError: (handicapError: unknown) => {
                      toast.success(successMessage);
                      toast.error(getErrorMessage(handicapError, "Unable to import handicaps"));
                      handleComplete();
                    },
                  });
                },
                onError: (error: unknown) => {
                  toast.error(getErrorMessage(error, "Unable to import memberships from Excel"));
                  setUploadProgress(0);
                },
              },
            );
          } else if (shouldImportMembers) {
            // Only import members
            importExcelMutation.mutate(
              { file: excelFile! },
              {
                onSuccess: (response) => {
                  const importedCount =
                    response.data?.createdMemberships ??
                    response.data?.imported ??
                    response.data?.total ??
                    0;
                  const successMessage =
                    response.message ?? `Imported ${importedCount} member${importedCount === 1 ? "" : "s"}`;
                  toast.success(successMessage);
                  handleComplete();
                },
                onError: (error: unknown) => {
                  toast.error(getErrorMessage(error, "Unable to import memberships from Excel"));
                  setUploadProgress(0);
                },
              },
            );
          } else if (shouldImportHandicaps) {
            // Only import handicaps
            extractHandicapsMutation.mutate(handicapFile!, {
              onSuccess: () => {
                toast.success("Handicaps imported");
                handleComplete();
              },
              onError: (error: unknown) => {
                toast.error(getErrorMessage(error, "Unable to import handicaps"));
                setUploadProgress(0);
              },
            });
          }
        }}
      >
        <div className="space-y-4">
          <label className="flex flex-col gap-2">
            <span className="text-xs font-semibold text-muted-foreground">
              Excel file (Memberships)
            </span>
            <input
              type="file"
              accept=".xlsx,.xls"
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                setExcelFile(file);
              }}
              className="w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <span className="text-[11px] text-muted-foreground">
              Accepted formats: .xls, .xlsx
            </span>
          </label>
          
          <div className="flex items-center gap-2">
            <Checkbox
              id="import-handicaps"
              checked={importHandicaps}
              onCheckedChange={(checked) => setImportHandicaps(checked === true)}
            />
            <label
              htmlFor="import-handicaps"
              className="text-sm font-medium text-foreground cursor-pointer"
            >
              Also import handicaps from PDF
            </label>
          </div>
          
          {importHandicaps && (
            <label className="flex flex-col gap-2">
              <span className="text-xs font-semibold text-muted-foreground">
                PDF file (Handicaps)
              </span>
              <input
                type="file"
                accept=".pdf"
                onChange={(event) => {
                  const file = event.target.files?.[0] ?? null;
                  setHandicapFile(file);
                }}
                className="w-full rounded-xl border border-primary/15 bg-card px-3 py-2 text-sm text-foreground transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <span className="text-[11px] text-muted-foreground">
                Accepted format: .pdf
              </span>
            </label>
          )}
        </div>
        
        {(importExcelMutation.isPending || extractHandicapsMutation.isPending) && uploadProgress > 0 && (
          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>
                {uploadProgress < UPLOAD_PROGRESS.PROCESSING_THRESHOLD ? "Upload progress" : "Processing file"}
              </span>
              <span className="font-semibold">
                {uploadProgress < UPLOAD_PROGRESS.PROCESSING_THRESHOLD ? `${uploadProgress}%` : "Processing..."}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-primary/10">
              <div
                className="h-full bg-primary transition-all duration-300 ease-out"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
            {uploadProgress >= UPLOAD_PROGRESS.PROCESSING_THRESHOLD && uploadProgress < UPLOAD_PROGRESS.COMPLETE_THRESHOLD && (
              <p className="text-[11px] text-muted-foreground">
                Processing file…
              </p>
            )}
          </div>
        )}
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={dialogMode === "add-member"}
        onOpenChange={(open) => {
          if (!open) setDialogMode(null);
        }}
        title="Add member"
        submitLabel="Add member"
        isSubmitting={createManualMembershipMutation.isPending}
        onSubmit={handleMemberSubmit}
        contentClassName="space-y-6"
        hideFooter
        headerActions={
          <AppDialogClose
            className="inline-flex h-10 w-10 items-center justify-center rounded-md border border-border bg-card text-foreground transition hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring"
            aria-label="Close dialog"
          >
            <X className="h-4 w-4" aria-hidden />
            <span className="sr-only">Close</span>
          </AppDialogClose>
        }
      >
        <FormSection
          title="Member identity"
        >
          <div className="grid gap-4 md:grid-cols-3">
            <FormField
              label="First name"
              value={memberForm.firstName}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, firstName: event.target.value }))
              }
              required
            />
            <FormField
              label="Middle name"
              value={memberForm.middleName}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, middleName: event.target.value }))
              }
            />
            <FormField
              label="Last name"
              value={memberForm.lastName}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, lastName: event.target.value }))
              }
              required
            />
            <FormField
              label="Title"
              value={memberForm.title}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, title: event.target.value }))
              }
              placeholder="Ms, Mr, Dr..."
            />
            <SelectField
              label="Gender"
              value={memberForm.gender || undefined}
              onChange={(value) =>
                setMemberForm((prev) => ({
                  ...prev,
                  gender: value === "unspecified" ? "" : value,
                }))
              }
              placeholder="Select gender"
              options={[
                { label: "Not specified", value: "unspecified" },
                { label: "Female", value: "female" },
                { label: "Male", value: "male" },
                { label: "Other", value: "other" },
              ]}
            />
            <FormField
              label="Date of birth"
              type="date"
              value={memberForm.dateOfBirth}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, dateOfBirth: event.target.value }))
              }
            />
          </div>
        </FormSection>

        <FormSection
          title="Contact & profile"
        >
          <div className="grid gap-4 md:grid-cols-2">
            <FormField
              label="Email"
              type="email"
              value={memberForm.email}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, email: event.target.value }))
              }
              helperText="Used for sign-in and receipts."
            />
            <FormField
              label="Phone number"
              value={memberForm.phoneNumber}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, phoneNumber: event.target.value }))
              }
              placeholder="+234..."
              helperText="Include the country code."
            />
            <FormField
              label="Profile image URL"
              value={memberForm.profileImageUrl}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, profileImageUrl: event.target.value }))
              }
              placeholder="https://..."
              helperText="Optional."
            />
            <FormField
              label="Address"
              value={memberForm.address}
              onChange={(event) =>
                setMemberForm((prev) => ({ ...prev, address: event.target.value }))
              }
              placeholder="Street, City, State, Country"
              helperText="Optional."
            />
          </div>
        </FormSection>

        <FormSection
          title="Membership plan"
        >
          <SelectField
            label="Membership plan"
            value={memberForm.membershipPlanId}
            onChange={(value) =>
              setMemberForm((prev) => ({
                ...prev,
                membershipPlanId: value,
              }))
            }
            options={plans.map((plan) => ({
              label: plan.planName,
              value: plan.id,
            }))}
            placeholder="Select membership plan"
            helperText="Sets the member's price and renewal."
          />
        </FormSection>

        <FormSection
          title="Membership entries"
        >
          <div className="space-y-3">
            {memberForm.memberships.map((membership, index) => (
              <div
                key={`membership-${index}`}
                className="grid gap-3 md:grid-cols-12 items-end"
              >
                <div className="md:col-span-5">
                  <FormField
                    label="Start date"
                    type="date"
                    value={membership.start_date}
                    onChange={(event) => {
                      setMemberForm((prev) => {
                        const updated = [...prev.memberships];
                        updated[index] = { ...updated[index], start_date: event.target.value };
                        return { ...prev, memberships: updated };
                      });
                    }}
                    required
                  />
                </div>
                <div className="md:col-span-6">
                  <SelectField
                    label="Status"
                    value={membership.status}
                    onChange={(value) => {
                      setMemberForm((prev) => {
                        const updated = [...prev.memberships];
                        updated[index] = { ...updated[index], status: value || "new" };
                        return { ...prev, memberships: updated };
                      });
                    }}
                    options={MEMBERSHIP_STATUS.map((status) => ({
                      label: status.label,
                      value: status.value,
                    }))}
                  />
                </div>
                {memberForm.memberships.length > 1 && (
                  <div className="flex items-end md:col-span-1">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="h-10 w-full text-xs text-red-600 hover:text-red-700"
                      onClick={() => {
                        setMemberForm((prev) => ({
                          ...prev,
                          memberships: prev.memberships.filter((_, i) => i !== index),
                        }));
                      }}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                )}
              </div>
            ))}
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="w-full rounded-lg border-dashed border-border text-xs text-foreground"
              onClick={() => {
                setMemberForm((prev) => ({
                  ...prev,
                  memberships: [...prev.memberships, { ...INITIAL_MEMBERSHIP_ENTRY }],
                }));
              }}
            >
              <Plus className="h-3.5 w-3.5 mr-2" />
              Add membership entry
            </Button>
          </div>
        </FormSection>

        <FormSection
          title="Handicap (optional)"
                  >
          <FormField
            label="Handicap"
            type="number"
            value={memberForm.handicap}
            onChange={(event) =>
              setMemberForm((prev) => ({ ...prev, handicap: event.target.value }))
            }
            placeholder="e.g. 18"
            helperText="Handicap index."
          />
        </FormSection>

        <FormSection
          title="Review & submit"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-muted-foreground">
              The member shows in the list straight away.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <AppDialogActionButton
                type="button"
                variant="ghost"
                onClick={() => setDialogMode(null)}
                disabled={createManualMembershipMutation.isPending}
              >
                Cancel
              </AppDialogActionButton>
              <AppDialogActionButton
                type="submit"
                variant="primary"
                loading={createManualMembershipMutation.isPending}
              >
                Add member
              </AppDialogActionButton>
            </div>
          </div>
        </FormSection>
      </AppFormDialog>

      <AppDetailDialog
        open={dialogMode === "plan-detail" && Boolean(selectedPlan)}
        onOpenChange={(open) => {
          if (!open) setDialogMode(null);
        }}
        title="Plan details"
        sections={planDetailSections}
        size="lg"
        actions={
          selectedPlan && canManage ? (
            <AppDialogActionButton
              variant="secondary"
              className="border border-red-200 bg-red-100 text-red-700"
              loading={deleteMembershipPlanMutation.isPending}
              onClick={() => setDeletePlanDialogOpen(true)}
            >
              Delete plan
            </AppDialogActionButton>
          ) : undefined
        }
      />

      <MemberDetailsDialog
        open={dialogMode === "member-detail" && Boolean(selectedAccount)}
        onOpenChange={(open) => {
          if (!open) setDialogMode(null);
        }}
        memberDetail={memberDetail}
        plans={plans}
        plansLoading={plansQuery.isLoading}
        onUpdateClick={() => {
          populateUpdateForm(memberDetail);
          setUpdateMembershipDialogOpen(true);
        }}
        onPaySubscription={canManage && memberDetail?.accountId && account?.id ? () => {
          setCheckoutMember(memberDetail);
          setDialogMode(null);
        } : undefined}
        onCancelClick={() => setCancelDialogOpen(true)}
        onDeleteHistoryClick={() => {
          setSelectedYears([]);
          setDeleteHistoryDialogOpen(true);
        }}
        onDeleteMemberClick={() => setDeleteMemberDialogOpen(true)}
        updateLoading={updateMembershipAccountMutation.isPending}
        cancelLoading={cancelMembershipMutation.isPending}
        deleteHistoryLoading={deleteMembershipHistoryMutation.isPending}
        deleteMemberLoading={deleteMembershipAccountMutation.isPending}
      />

      {checkoutMember?.accountId && account?.id ? (
        <SubscriptionCheckoutSheet
          key={checkoutMember.accountId}
          accountId={checkoutMember.accountId}
          clerkId={account.id}
          memberName={[checkoutMember.firstName, checkoutMember.lastName].filter(Boolean).join(" ") || "Member"}
          onClose={() => {
            setCheckoutMember(null);
            setDialogMode("member-detail");
          }}
        />
      ) : null}

      <AppFormDialog
        tone="danger"
        size="sm"
        open={cancelDialogOpen}
        onOpenChange={(open) => {
          setCancelDialogOpen(open);
          if (!open) {
            setCancelReason("");
          }
        }}
        title="Cancel membership"
        submitLabel="Cancel membership"
        cancelLabel="Close"
        isSubmitting={cancelMembershipMutation.isPending}
        onSubmit={(event) => {
          event.preventDefault();
          if (!memberDetail?.id) {
            toast.error("Unable to determine membership ID");
            return;
          }
          cancelMembershipMutation.mutate(
            {
              membershipId: memberDetail.id,
              payload: { cancellationReason: cancelReason || undefined },
            },
            {
              onSuccess: () => {
                toast.success("Membership cancelled");
                setCancelDialogOpen(false);
                setCancelReason("");
                setSelectedAccount((prev) =>
                  prev && prev.id === memberDetail.id
                    ? { ...prev, status: "cancelled" }
                    : prev,
                );
              },
              onError: (error: unknown) => {
                toast.error(getErrorMessage(error, "Unable to cancel membership"));
              },
            },
          );
        }}
      >
        <TextareaField
          label="Cancellation reason (optional)"
          value={cancelReason}
          onChange={(event) => setCancelReason(event.target.value)}
          placeholder="Provide additional context for this cancellation"
        />
      </AppFormDialog>

      <AppFormDialog
        tone="danger"
        size="sm"
        open={bulkDialogOpen}
        onOpenChange={(open) => {
          setBulkDialogOpen(open);
          if (!open) setBulkConfirmText("");
        }}
        title={`Remove membership from ${selectedCount} member${selectedCount === 1 ? "" : "s"}?`}
        submitLabel={bulkRemoveMutation.isPending ? "Removing…" : "Remove membership"}
        cancelLabel="Cancel"
        isSubmitting={bulkRemoveMutation.isPending}
        onSubmit={() => void handleBulkRemove()}
      >
        {selectedCount > 50 ? (
          <FormField
            label={`Type REMOVE to confirm (${selectedCount} members)`}
            value={bulkConfirmText}
            onChange={(event) => setBulkConfirmText(event.target.value)}
            placeholder="REMOVE"
          />
        ) : null}
      </AppFormDialog>

      <AppFormDialog
        tone="danger"
        size="sm"
        open={deleteMemberDialogOpen}
        onOpenChange={(open) => {
          setDeleteMemberDialogOpen(open);
        }}
        title="Delete member"
        submitLabel="Delete member"
        cancelLabel="Close"
        isSubmitting={deleteMembershipAccountMutation.isPending}
        onSubmit={handleDeleteMemberSubmit}
      >
        <CheckboxField
          label="Delete all memberships linked to this account"
          checked={deleteMemberOptions.deleteMemberships}
          onChange={(checked) =>
            setDeleteMemberOptions((prev) => ({ ...prev, deleteMemberships: checked }))
          }
        />
        <p className="text-xs text-muted-foreground">
          If unticked, memberships are cancelled, not deleted.
        </p>
        <CheckboxField
          label="Hard delete the account and all associated data"
          checked={deleteMemberOptions.hardDelete}
          onChange={(checked) =>
            setDeleteMemberOptions((prev) => ({ ...prev, hardDelete: checked }))
          }
        />
        <p className="text-xs text-muted-foreground">
          Can&apos;t be undone. Only use this if the golfer asks to be fully removed.
        </p>
      </AppFormDialog>

      <AppFormDialog
        tone="danger"
        size="sm"
        open={deleteHistoryDialogOpen}
        onOpenChange={(open) => {
          setDeleteHistoryDialogOpen(open);
          if (!open) {
            setSelectedYears([]);
          }
        }}
        title="Delete Membership History"
        submitLabel="Delete history"
        cancelLabel="Cancel"
        isSubmitting={deleteMembershipHistoryMutation.isPending}
        onSubmit={handleDeleteHistorySubmit}
      >
        {memberDetail?.membershipStatus && Object.keys(memberDetail.membershipStatus).length > 0 ? (
          <div className="space-y-3">
            <Label className="text-sm font-medium text-foreground">
              Years to delete
            </Label>
            <div className="grid grid-cols-2 gap-2 max-h-[300px] overflow-y-auto">
              {Object.keys(memberDetail.membershipStatus)
                .map(Number)
                .sort((a, b) => b - a)
                .map((year) => {
                  const fieldId = `year-${year}`;
                  return (
                    <label
                      key={year}
                      htmlFor={fieldId}
                      className="flex items-center gap-3 rounded-md border border-border bg-card p-2 cursor-pointer hover:bg-muted transition"
                    >
                      <Checkbox
                        id={fieldId}
                        checked={selectedYears.includes(year)}
                        onCheckedChange={(checked) => {
                          if (checked) {
                            setSelectedYears((prev) => [...prev, year]);
                          } else {
                            setSelectedYears((prev) => prev.filter((y) => y !== year));
                          }
                        }}
                      />
                      <span className="text-sm font-medium text-foreground flex-1">
                        {year}
                      </span>
                      <StatusBadge
                        status={memberDetail.membershipStatus?.[year.toString()] as string}
                      />
                    </label>
                  );
                })}
            </div>
            {selectedYears.length > 0 && selectedYears.length >= Object.keys(memberDetail.membershipStatus).length ? (
              <p className="text-xs text-destructive font-medium">
                Leave at least one year. Deleting every year removes the membership itself.
              </p>
            ) : selectedYears.length > 0 && (
              <p className="text-xs text-amber-600 font-medium">
                Warning: You are about to delete membership history for {selectedYears.length} year(s): {selectedYears.sort((a, b) => b - a).join(", ")}
              </p>
            )}
          </div>
        ) : (
          <p className="text-sm text-foreground/70">
            No membership history to delete.
          </p>
        )}
      </AppFormDialog>

      <AppFormDialog
        as="sheet"
        open={updateMembershipDialogOpen}
        onOpenChange={(open) => {
          setUpdateMembershipDialogOpen(open);
          if (open && memberDetail) {
            // Populate form when dialog opens
            populateUpdateForm(memberDetail);
          } else if (!open) {
            // Reset form when dialog closes
            setUpdateMembershipForm(INITIAL_UPDATE_MEMBERSHIP_FORM);
          }
        }}
        title="Edit membership"
        submitLabel="Save changes"
        cancelLabel="Cancel"
        size="xl"
        isSubmitting={updateMembershipAccountMutation.isPending}
        onSubmit={(event) => {
          event.preventDefault();
          
          if (!selectedAccount?.id) {
            toast.error("Unable to determine membership account ID");
            return;
          }
          
          // Build payload - only include fields that have values
          const payload: UpdateMembershipAccountRequest = {};
          
          if (updateMembershipForm.status) {
            payload.status = updateMembershipForm.status;
          }
          if (updateMembershipForm.membership_plan_id) {
            payload.membership_plan_id = updateMembershipForm.membership_plan_id;
          }
          if (updateMembershipForm.auto_renewal !== undefined) {
            payload.auto_renewal = updateMembershipForm.auto_renewal;
          }
          if (updateMembershipForm.form_url) {
            payload.form_url = updateMembershipForm.form_url || null;
          }
          if (updateMembershipForm.paystack_subscription_code) {
            payload.paystack_subscription_code = updateMembershipForm.paystack_subscription_code || null;
          }
          
          // Build account object - only include fields that have values
          const accountFields: Record<string, unknown> = {};
          if (updateMembershipForm.account.first_name) accountFields.first_name = updateMembershipForm.account.first_name;
          if (updateMembershipForm.account.last_name) accountFields.last_name = updateMembershipForm.account.last_name;
          if (updateMembershipForm.account.middle_name !== undefined) accountFields.middle_name = updateMembershipForm.account.middle_name || null;
          if (updateMembershipForm.account.email) accountFields.email = updateMembershipForm.account.email || null;
          if (updateMembershipForm.account.phone_number) accountFields.phone_number = updateMembershipForm.account.phone_number || null;
          if (updateMembershipForm.account.gender) accountFields.gender = updateMembershipForm.account.gender;
          if (updateMembershipForm.account.title !== undefined) accountFields.title = updateMembershipForm.account.title || null;
          if (updateMembershipForm.account.address) accountFields.address = updateMembershipForm.account.address || null;
          if (updateMembershipForm.account.date_of_birth) accountFields.date_of_birth = updateMembershipForm.account.date_of_birth || null;
          if (updateMembershipForm.account.profile_image_url) accountFields.profile_image_url = updateMembershipForm.account.profile_image_url || null;
          if (isAdmin) {
            accountFields.is_active = updateMembershipForm.account.is_active;
            accountFields.is_verified = updateMembershipForm.account.is_verified;
          }
          
          if (Object.keys(accountFields).length > 0) {
            payload.account = accountFields as typeof payload.account;
          }
          
          updateMembershipAccountMutation.mutate(
            {
              id: selectedAccount.id,
              data: payload,
              year: updateMembershipForm.year,
            },
            {
              onSuccess: (response) => {
                toast.success(
                  (response && "message" in response && typeof response.message === "string"
                    ? response.message
                    : "Membership updated"),
                );
                setUpdateMembershipDialogOpen(false);
                setDialogMode(null);
              },
              onError: (error: unknown) => {
                toast.error(getErrorMessage(error, "Unable to update membership"));
              },
            },
          );
        }}
      >
        <div className="flex flex-col gap-6">
          {/* Year Selector */}
          <div className="flex flex-col gap-2">
            <Label className="text-xs font-semibold text-foreground">
              Year
            </Label>
            <Select
              value={updateMembershipForm.year}
              onValueChange={(value) => {
                setUpdateMembershipForm((prev) => {
                  const next = { ...prev, year: value };
                  const mappedStatus =
                    memberDetail?.membershipStatus && value in memberDetail.membershipStatus
                      ? memberDetail.membershipStatus[value]
                      : undefined;
                  return {
                    ...next,
                    status: editableStatus(mappedStatus),
                    membership_plan_id:
                      next.membership_plan_id ||
                      memberDetail?.planId ||
                      (memberDetail as unknown as { membershipPlanId?: string | null })?.membershipPlanId ||
                      "",
                  };
                });
              }}
            >
              <SelectTrigger className="h-10 rounded-xl border border-primary/15 bg-card">
                <SelectValue placeholder="Select year" />
              </SelectTrigger>
              <SelectContent>
                {[...new Set([
                  ...Array.from({ length: 12 }, (_, index) => String(new Date().getFullYear() - 10 + index)),
                  ...Object.keys(memberDetail?.membershipStatus ?? {}),
                  updateMembershipForm.year,
                ])].sort((a, b) => Number(b) - Number(a)).map((year) => (
                  <SelectItem key={year} value={year}>{year}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Membership Fields */}
          <FormSection title="Membership Details">
            <div className="grid gap-4 md:grid-cols-2">
              <SelectField
                label="Status"
                value={updateMembershipForm.status}
                onChange={(value) =>
                  setUpdateMembershipForm((prev) => ({ ...prev, status: value as typeof prev.status }))
                }
                options={MEMBERSHIP_STATUS.map((status) => ({
                  label: status.label,
                  value: status.value,
                }))}
              />
              <SelectField
                label="Membership Plan"
                value={updateMembershipForm.membership_plan_id}
                onChange={(value) =>
                  setUpdateMembershipForm((prev) => ({ ...prev, membership_plan_id: value }))
                }
                options={plans.map((plan) => ({
                  label: `${plan.planName} (${plan.membershipType})`,
                  value: plan.id ?? "",
                }))}
              />
            </div>
            <details className="mt-4 rounded-lg border px-4 py-3">
              <summary className="cursor-pointer text-sm font-medium">Billing settings</summary>
              <div className="mt-3 grid gap-4 md:grid-cols-2">
                <CheckboxField
                  label="Auto Renewal"
                  checked={updateMembershipForm.auto_renewal}
                  onChange={(checked) =>
                    setUpdateMembershipForm((prev) => ({ ...prev, auto_renewal: checked }))
                  }
                />
                <FormField
                  label="Form URL"
                  type="url"
                  value={updateMembershipForm.form_url}
                  onChange={(event) =>
                    setUpdateMembershipForm((prev) => ({ ...prev, form_url: event.target.value }))
                  }
                  placeholder="https://..."
                />
                <FormField
                  label="Paystack Subscription Code"
                  value={updateMembershipForm.paystack_subscription_code}
                  onChange={(event) =>
                    setUpdateMembershipForm((prev) => ({ ...prev, paystack_subscription_code: event.target.value }))
                  }
                  placeholder="SUB_..."
                />
              </div>
            </details>
          </FormSection>

          {/* Account Fields */}
          <FormSection title="Account Information">
            <div className="grid gap-4 md:grid-cols-2">
              <FormField
                label="First Name"
                value={updateMembershipForm.account.first_name}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, first_name: event.target.value },
                  }))
                }
              />
              <FormField
                label="Last Name"
                value={updateMembershipForm.account.last_name}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, last_name: event.target.value },
                  }))
                }
              />
              <FormField
                label="Middle Name"
                value={updateMembershipForm.account.middle_name || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, middle_name: event.target.value || null },
                  }))
                }
              />
              <FormField
                label="Email"
                type="email"
                value={updateMembershipForm.account.email || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, email: event.target.value || null },
                  }))
                }
              />
              <FormField
                label="Phone Number"
                type="tel"
                value={updateMembershipForm.account.phone_number || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, phone_number: event.target.value || null },
                  }))
                }
              />
              <FormField
                label="Gender"
                value={updateMembershipForm.account.gender}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, gender: event.target.value },
                  }))
                }
                placeholder="Male, Female, etc."
              />
              <FormField
                label="Title"
                value={updateMembershipForm.account.title || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, title: event.target.value || null },
                  }))
                }
                placeholder="Mr, Mrs, Ms, Dr, etc."
              />
              <FormField
                label="Date of Birth"
                type="date"
                value={updateMembershipForm.account.date_of_birth || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, date_of_birth: event.target.value || null },
                  }))
                }
              />
              <FormField
                label="Address"
                value={updateMembershipForm.account.address || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, address: event.target.value || null },
                  }))
                }
              />
              <FormField
                label="Profile Image URL"
                type="url"
                value={updateMembershipForm.account.profile_image_url || ""}
                onChange={(event) =>
                  setUpdateMembershipForm((prev) => ({
                    ...prev,
                    account: { ...prev.account, profile_image_url: event.target.value || null },
                  }))
                }
                placeholder="https://..."
              />
              {isAdmin ? (
                <>
                  <CheckboxField
                    label="Is Active"
                    checked={updateMembershipForm.account.is_active}
                    onChange={(checked) =>
                      setUpdateMembershipForm((prev) => ({
                        ...prev,
                        account: { ...prev.account, is_active: checked },
                      }))
                    }
                  />
                  <CheckboxField
                    label="Is Verified"
                    checked={updateMembershipForm.account.is_verified}
                    onChange={(checked) =>
                      setUpdateMembershipForm((prev) => ({
                        ...prev,
                        account: { ...prev.account, is_verified: checked },
                      }))
                    }
                  />
                </>
              ) : null}
            </div>
          </FormSection>
        </div>
      </AppFormDialog>

      <AppFormDialog
        tone="danger"
        size="sm"
        open={deletePlanDialogOpen}
        onOpenChange={(open) => {
          setDeletePlanDialogOpen(open);
        }}
        title="Delete membership plan"
        submitLabel="Delete plan"
        cancelLabel="Close"
        isSubmitting={deleteMembershipPlanMutation.isPending}
        onSubmit={handleDeletePlanSubmit}
      >
        <CheckboxField
          label="Force delete by cancelling or removing linked memberships"
          checked={deletePlanOptions.force}
          onChange={(checked) => setDeletePlanOptions((prev) => ({ ...prev, force: checked }))}
        />
        <p className="text-xs text-muted-foreground">
          Also cancels or deletes memberships on this plan.
        </p>
        <CheckboxField
          label="Hard delete the plan record"
          checked={deletePlanOptions.hardDelete}
          onChange={(checked) => setDeletePlanOptions((prev) => ({ ...prev, hardDelete: checked }))}
        />
        <p className="text-xs text-muted-foreground">
          If unticked, the plan is marked inactive and kept for reports.
        </p>
      </AppFormDialog>

      <AppFormDialog
        open={exportDialogOpen}
        onOpenChange={setExportDialogOpen}
        title="Export Members Report"
        submitLabel="Export"
        cancelLabel="Cancel"
        isSubmitting={generateReportMutation.isPending}
        onSubmit={() => handleExportMembers()}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            <SelectField
              label="Format"
              value={exportFilters.format}
              onChange={(value) =>
                setExportFilters((prev) => ({ ...prev, format: value as "pdf" | "excel" | "json" }))
              }
              options={[
                { label: "Excel", value: "excel" },
                { label: "PDF", value: "pdf" },
                { label: "JSON", value: "json" },
              ]}
            />

            <p className="text-xs text-muted-foreground sm:col-span-2">
              The file lists the members shown on the page, with the page&apos;s filters and sort.
            </p>

            <SelectField
              label="Text Align"
              value={exportFilters.textAlign || "all"}
              onChange={(value) =>
                setExportFilters((prev) => ({
                  ...prev,
                  textAlign: value === "all" ? undefined : (value as "center" | "left" | "right"),
                }))
              }
              options={[
                { label: "Default", value: "all" },
                { label: "Left", value: "left" },
                { label: "Center", value: "center" },
                { label: "Right", value: "right" },
              ]}
            />
          </div>

          <FormField
            label="Report Title"
            value={exportFilters.title}
            onChange={(e) => setExportFilters((prev) => ({ ...prev, title: e.target.value }))}
            placeholder="TYB-IGCC MEMBERS LIST"
          />

          <MultiSelectMembers
            label="Exclude Members"
            selected={exportFilters.excludeMembers}
            onChange={(selected) =>
              setExportFilters((prev) => ({ ...prev, excludeMembers: selected }))
            }
            members={memberAccounts}
          />

          <MultiSelectFields
            label="Exclude Fields"
            selected={exportFilters.excludeFields}
            onChange={(selected) =>
              setExportFilters((prev) => ({ ...prev, excludeFields: selected }))
            }
          />

          <SelectField
            label="Empty Status Text"
            value={exportFilters.emptyStatusText || undefined}
            onChange={(value) =>
              setExportFilters((prev) => ({ ...prev, emptyStatusText: value }))
            }
            options={[
              { label: "Outstanding", value: "Outstanding" },
              { label: "Not Paid", value: "Not Paid" },
              { label: "Pending", value: "Pending" },
              { label: "Unpaid", value: "Unpaid" },
              { label: "Due", value: "Due" },
              { label: "Overdue", value: "Overdue" },
            ]}
            placeholder="Select status text (optional)"
            helperText="Text to display for empty status fields"
          />

          <div className="flex flex-col gap-3">
            <CheckboxField
              label="Use 'N/A' for empty values"
              checked={exportFilters.useNa}
              onChange={(checked) =>
                setExportFilters((prev) => ({ ...prev, useNa: checked }))
              }
            />
            <CheckboxField
              label="Exclude Initials"
              checked={exportFilters.excludeInitials}
              onChange={(checked) =>
                setExportFilters((prev) => ({ ...prev, excludeInitials: checked }))
              }
            />
          </div>
        </div>
      </AppFormDialog>
    </div>
  );
}

function MultiSelectMembers({ label, selected, onChange, members }: { label: string; selected: string[]; onChange: (selected: string[]) => void; members: MembershipAccount[] }) {
  const options = useMemo(() => {
    return members
      .filter((member) => member.tybNumber)
      .map((member) => {
        const nameParts = getMemberNameParts(member);
        const fullName = [
          nameParts.title,
          nameParts.lastName,
          nameParts.firstName,
          nameParts.middleName,
        ]
          .filter(Boolean)
          .join(" ");
        return {
          id: member.tybNumber!,
          name: fullName || "Unknown",
          subtitle: member.tybNumber!,
        };
      });
  }, [members]);

  return (
    <MultiSelect
      label={label}
      selected={selected}
      onChange={onChange}
      options={options}
      placeholder="Select members to exclude..."
      searchPlaceholder="Search members by name or Membership ID (TYB/E118)..."
      emptyMessage="No members available"
    />
  );
}

function MultiSelectFields({ label, selected, onChange }: { label: string; selected: string[]; onChange: (selected: string[]) => void }) {
  const fieldOptions = useMemo(() => [
    { id: "title", name: "Title" },
    { id: "first_name", name: "First Name" },
    { id: "last_name", name: "Last Name" },
    { id: "middle_name", name: "Middle Name" },
    { id: "tybid", name: "TYBID (legacy)" },
    { id: "membership_number", name: "Membership Number" },
    { id: "membership_plan", name: "Membership Plan" },
    { id: "membership_status", name: "Membership Status" }
  ], []);

  return (
    <MultiSelect
      label={label}
      selected={selected}
      onChange={onChange}
      options={fieldOptions}
      placeholder="Select fields to exclude..."
      searchPlaceholder="Search fields..."
      emptyMessage="No fields available"
    />
  );
}








