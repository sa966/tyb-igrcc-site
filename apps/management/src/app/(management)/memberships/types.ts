
export type ActiveTab = "plans" | "members" | "requests";

export type DialogMode =
  | "create-plan"
  | "plan-detail"
  | "member-detail"
  | "add-member"
  | null;

export type PlanFormState = {
  planName: string;
  membershipType: "monthly" | "yearly" | "lifetime";
  durationMonths: string;
  description: string;
  basePrice: string;
  recurringFee: string;
  discountPercentage: string;
  isActive: boolean;
  benefits: string;
  restrictions: string;
};

export type MembershipEntry = {
  start_date: string;
  status: string;
};

export type MemberFormState = {
  firstName: string;
  middleName: string;
  lastName: string;
  title: string;
  email: string;
  phoneNumber: string;
  gender: string;
  dateOfBirth: string;
  profileImageUrl: string;
  address: string;
  handicap: string;
  membershipPlanId: string;
  memberships: MembershipEntry[];
};

export type DeleteMemberOptions = {
  deleteMemberships: boolean;
  hardDelete: boolean;
};

export type DeletePlanOptions = {
  force: boolean;
  hardDelete: boolean;
};

export type UpdateMembershipFormState = {
  year: string;
  status: "" | NonNullable<import("@/api/schemas/membership.schema").UpdateMembershipAccountRequest["status"]>;
  membership_plan_id: string;
  auto_renewal: boolean;
  form_url: string;
  paystack_subscription_code: string;
  account: {
    first_name: string;
    last_name: string;
    middle_name: string | null;
    email: string | null;
    phone_number: string | null;
    gender: string;
    title: string | null;
    address: string | null;
    date_of_birth: string | null;
    profile_image_url: string | null;
    is_active: boolean;
    is_verified: boolean;
  };
};

export type ExportFilterState = {
  format: "pdf" | "excel" | "json";
  status?: "active" | "expired" | "cancelled";
  excludeMembers: string[];
  sortBy?: "first_name" | "tybid" | "last_name" | "membership_plan";
  sortOrder: "asc" | "desc";
  title: string;
  excludeFields: string[];
  useNa: boolean;
  excludeInitials: boolean;
  emptyStatusText: string;
  textAlign?: "center" | "left" | "right";
};

export type InfoRow = {
  label: string;
  value: React.ReactNode;
};

export type MemberDetailSection = {
  title: string;
  description?: string;
  content: React.ReactNode;
  accent?: boolean;
};

export type PlanDetailSection = {
  title: string;
  description: string;
  content: React.ReactNode;
  accent?: boolean;
};
