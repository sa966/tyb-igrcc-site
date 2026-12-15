import { VALIDATION } from "@/constants";
import type {
  PlanFormState,
  MemberFormState,
  MembershipEntry,
  DeleteMemberOptions,
  DeletePlanOptions,
  UpdateMembershipFormState,
  ExportFilterState,
} from "./types";

export const INITIAL_PLAN_FORM: PlanFormState = {
  planName: "",
  membershipType: "monthly",
  durationMonths: String(VALIDATION.DEFAULT_DURATION_MONTHS),
  description: "",
  basePrice: "0",
  // Default yearly subscription: ₦70,000 individual (₦200,000 for a family plan).
  recurringFee: "70000",
  discountPercentage: "",
  isActive: true,
  benefits: "",
  restrictions: "",
};

export const INITIAL_MEMBERSHIP_ENTRY: MembershipEntry = {
  start_date: "",
  status: "active",
};

export const INITIAL_MEMBER_FORM: MemberFormState = {
  firstName: "",
  middleName: "",
  lastName: "",
  title: "",
  email: "",
  phoneNumber: "",
  gender: "",
  dateOfBirth: "",
  profileImageUrl: "",
  address: "",
  handicap: "",
  membershipPlanId: "",
  memberships: [{ ...INITIAL_MEMBERSHIP_ENTRY }],
};

export const INITIAL_DELETE_MEMBER_OPTIONS: DeleteMemberOptions = {
  deleteMemberships: true,
  hardDelete: false,
};

export const INITIAL_DELETE_PLAN_OPTIONS: DeletePlanOptions = {
  force: false,
  hardDelete: false,
};

export const INITIAL_UPDATE_MEMBERSHIP_FORM: UpdateMembershipFormState = {
  year: new Date().getFullYear().toString(),
  status: "",
  membership_plan_id: "",
  auto_renewal: false,
  form_url: "",
  paystack_subscription_code: "",
  account: {
    first_name: "",
    last_name: "",
    middle_name: null,
    email: null,
    phone_number: null,
    gender: "",
    title: null,
    address: null,
    date_of_birth: null,
    profile_image_url: null,
    is_active: true,
    is_verified: true,
  },
};

export const INITIAL_EXPORT_FILTER: ExportFilterState = {
  format: "pdf",
  status: undefined,
  excludeMembers: [],
  sortBy: "last_name",
  sortOrder: "asc",
  title: "TYB-IGCC MEMBERS LIST",
  excludeFields: ["membership_number"],
  useNa: false,
  excludeInitials: false,
  emptyStatusText: "",
  textAlign: undefined,
};
