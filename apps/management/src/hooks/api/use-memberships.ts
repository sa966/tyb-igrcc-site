import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  bulkRemoveMembership,
  type BulkRemoveMembershipInput,
  cancelMembership,
  createMembershipPlan,
  createManualMembership,
  deleteMembershipAccount,
  deleteMembershipPlan,
  generateMembersReport,
  getMembershipAccount,
  getMembershipAccounts,
  getMembershipPlans,
  getPublicMemberByPublicId,
  importMemberships,
  importMembershipsFromExcel,
  submitMemberChangeRequest,
  submitMemberAdditions,
  submitJoinRequest,
  getPublicPlans,
  getMemberChangeRequests,
  reviewMemberChangeRequest,
  type MemberChangeRequestParams,
  searchMembers,
  type MembershipAccountsResult,
  type MembershipPlansResult,
  updateMembershipAccount,
  updateMembershipPlanFees,
  getRenewalSettings,
  updateRenewalSettings,
  type RenewalSettings,
  deleteMembershipHistory,
  uploadMembershipForm,
  extractHandicaps,
} from '@/api/agents/membership';
import type {
  CancelMembershipRequest,
  CreateMembershipPlanRequest,
  CreateManualMembershipRequest,
  DeleteMembershipAccountParams,
  DeleteMembershipPlanParams,
  GenerateMembersReportParams,
  GetMembershipAccountResponse,
  GetMembershipAccountsParams,
  GetMembershipPlansParams,
  ImportMembershipsRequest,
  PublicMemberDetail,
  SearchMembersParams,
  UpdateMembershipAccountRequest,
  UpdateMembershipPlanFeesRequest,
  DeleteMembershipHistoryRequest,
  UploadMembershipFormResponse,
} from '@/api/schemas/membership.schema';

const MEMBERSHIPS_QUERY_BASE = ['management', 'memberships'] as const;
const PUBLIC_MEMBERSHIPS_QUERY_BASE = ['public', 'memberships'] as const;

export const useMembershipPlans = (
  params?: GetMembershipPlansParams,
  options?: { enabled?: boolean },
) => {
  const serialized = params ? JSON.stringify(params) : 'all';

  return useQuery({
    queryKey: [...MEMBERSHIPS_QUERY_BASE, 'plans', serialized],
    queryFn: () => getMembershipPlans(params),
    enabled: options?.enabled,
    select: (result: MembershipPlansResult) => result,
  });
};

export const useMembershipAccounts = (params?: GetMembershipAccountsParams) => {
  const serialized = params ? JSON.stringify(params) : 'all';

  return useQuery({
    queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts', serialized],
    queryFn: () => getMembershipAccounts(params),
    select: (result: MembershipAccountsResult) => result,
  });
};

export const useMembershipAccount = (accountId?: string, year?: string) =>
  useQuery({
    queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account', accountId, year],
    queryFn: () => getMembershipAccount(accountId ?? '', year),
    enabled: Boolean(accountId),
    select: (response: GetMembershipAccountResponse) => response.data ?? null,
  });

export const useCreateMembershipPlan = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateMembershipPlanRequest) => createMembershipPlan(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'plans'] });
    },
  });
};

export const useUpdateMembershipPlanFees = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ planId, data }: { planId: string; data: UpdateMembershipPlanFeesRequest }) =>
      updateMembershipPlanFees(planId, data),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'plans'] });
    },
  });
};

export const useRenewalSettings = () =>
  useQuery({
    queryKey: [...MEMBERSHIPS_QUERY_BASE, 'renewal-settings'],
    queryFn: getRenewalSettings,
  });

export const useUpdateRenewalSettings = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<RenewalSettings>) => updateRenewalSettings(data),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'renewal-settings'] });
    },
  });
};

export const useUploadMembershipForm = () =>
  useMutation({
    mutationFn: (file: File): Promise<UploadMembershipFormResponse> => uploadMembershipForm(file),
  });

export const useExtractHandicaps = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (file: File) => extractHandicaps(file),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] });
    },
  });
};

export const useImportMemberships = (
  format: 'json' | 'excel' = 'json',
  onProgress?: (progress: number) => void
) => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: ImportMembershipsRequest | { file: File }) => {
      if (format === 'json') {
        return importMemberships(payload as ImportMembershipsRequest, 'json');
      }

      const { file } = payload as { file: File };
      return importMembershipsFromExcel(file, onProgress);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] });
    },
  });
};

export const useCancelMembership = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ membershipId, payload }: { membershipId: string; payload: CancelMembershipRequest }) =>
      cancelMembership(membershipId, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

export const useCreateManualMembership = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: CreateManualMembershipRequest) => createManualMembership(payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

export const useDeleteMembershipAccount = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      params,
    }: {
      id: string;
      params?: DeleteMembershipAccountParams;
    }) => deleteMembershipAccount(id, params),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

export const useUpdateMembershipAccount = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      data,
      year,
    }: {
      id: string;
      data: UpdateMembershipAccountRequest;
      year?: string;
    }) => updateMembershipAccount(id, data, year),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

export const useDeleteMembershipHistory = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      data,
      year,
    }: {
      id: string;
      data: DeleteMembershipHistoryRequest;
      year?: string;
    }) => deleteMembershipHistory(id, data, year),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

export const useDeleteMembershipPlan = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      planId,
      params,
    }: {
      planId: string;
      params?: DeleteMembershipPlanParams;
    }) => deleteMembershipPlan(planId, params),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'plans'] });
    },
  });
};

/** Public member card, keyed by the person's opaque public id (never TYBID). */
export const usePublicMemberByPublicId = (publicId?: string) =>
  useQuery({
    queryKey: [...PUBLIC_MEMBERSHIPS_QUERY_BASE, 'member', publicId],
    enabled: Boolean(publicId),
    queryFn: () => getPublicMemberByPublicId(publicId!),
    select: (data: PublicMemberDetail) => data,
  });

export const useGenerateMembersReport = () => {
  return useMutation({
    mutationFn: (params: GenerateMembersReportParams) => generateMembersReport(params),
  });
};

export const useSearchMembers = (params: SearchMembersParams) => {
  const serialized = JSON.stringify(params);

  return useQuery({
    queryKey: [...MEMBERSHIPS_QUERY_BASE, 'search', serialized],
    queryFn: () => searchMembers(params),
    enabled: Boolean(params.query && params.query.length > 0),
  });
};
export const useBulkRemoveMembership = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: BulkRemoveMembershipInput) => bulkRemoveMembership(input),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

/** Public repository: a member's own update, or a new family member / colleague for staff review. */
export const useSubmitMemberChangeRequest = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: submitMemberChangeRequest,
    onSuccess: (_data, input) =>
      queryClient.invalidateQueries({ queryKey: [...PUBLIC_MEMBERSHIPS_QUERY_BASE, 'member', input.publicId] }),
  });
};

export const useSubmitMemberAdditions = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: submitMemberAdditions,
    onSuccess: (_data, input) =>
      queryClient.invalidateQueries({ queryKey: [...PUBLIC_MEMBERSHIPS_QUERY_BASE, 'member', input.publicId] }),
  });
};

export const useMemberChangeRequests = (params: MemberChangeRequestParams = {}, options?: { enabled?: boolean }) =>
  useQuery({
    queryKey: [...MEMBERSHIPS_QUERY_BASE, 'change-requests', params],
    queryFn: () => getMemberChangeRequests(params),
    enabled: options?.enabled,
    placeholderData: keepPreviousData,
  });

export const useReviewMemberChangeRequest = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: reviewMemberChangeRequest,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'change-requests'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'accounts'] }),
        queryClient.invalidateQueries({ queryKey: [...MEMBERSHIPS_QUERY_BASE, 'account'] }),
      ]);
    },
  });
};

export const usePublicPlans = (options?: { enabled?: boolean }) =>
  useQuery({
    queryKey: [...PUBLIC_MEMBERSHIPS_QUERY_BASE, 'plans'],
    queryFn: getPublicPlans,
    enabled: options?.enabled,
    staleTime: 10 * 60 * 1000,
  });

/** Public repository: someone not listed asks to be added. */
export const useSubmitJoinRequest = () => useMutation({ mutationFn: submitJoinRequest });

