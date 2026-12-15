import { apiClient } from "../client";
import { toCamelCaseDeep } from "@/lib/case";

/** Filters for the financial report (club days, YYYY-MM-DD). */
export type FinanceFilters = {
  start: string;
  end: string;
  types?: string[];
  channels?: string[];
  account?: string;
  q?: string;
};

type Moved = { count: number; amount: number };

/** GET /finance/report/ (see apps/api/src/modules/finance/service.py). Only the fields the page shows. */
export type FinanceReport = {
  filters: { start: string; end: string; types: string[]; channels: string[]; account?: string | null; accountName?: string | null; q?: string | null };
  summary: {
    cashByChannel: Array<[string, number]>;
    cashTotal: number;
    cashForSales: number;
    paidFromWallets: number;
    refunds: number;
    revenueNet: number;
    paystackFees: number;
    paystackCharged: number;
    feesPaidByCustomers: number;
    feesPaidByClub: number;
    netCashAfterFees: number;
  };
  receivedByPurpose: Array<{ purpose: string; count: number; paystack: number; manual: number; amount: number }>;
  splitAccounts: Array<{ key: string; account: string; bank: string; share: number; fees: number; netShare: number; payments: number; payouts: number; paidOut: number | null; awaiting: number | null }>;
  splitAccountsError?: string | null;
  daily: Array<{ day: string; cashTotal: number; intoWallets: number; fromWallets: number; revenue: number; refunds: number }>;
  wallet: {
    opening: number;
    topupPaystack: Moved;
    topupStaff: Moved;
    refunds: Moved;
    spend: Moved;
    debitStaff: Moved;
    closing: number;
    difference: number;
  };
  payments: Array<{ date: string; accountId?: string | null; reference: string; payer: string; type: string; channel: string; status: string; amount: number; fee: number | null }>;
  walletLedger: Array<{ date: string; accountId: string; member: string; movement: string; amount: number; balanceAfter: number }>;
};

/** GET /finance/payouts/ (see apps/api/src/modules/finance/payouts.py). */
export type PayoutsReport = {
  accounts: Array<{ key: string; name: string }>;
  summary: Array<{ key: string; account: string; bank: string; payouts: number; transactions: number; gross: number; fees: number; deductions: number; net: number; pending: number }>;
  payouts: Array<{ id: number; accountKey: string; account: string; bank: string; date: string | null; status: string; transactions: number; gross: number; fees: number; deductions: number; net: number }>;
  reconciliation: null | {
    paystack: { count: number; gross: number; fees: number; net: number };
    matched: { count: number; amount: number };
    missingFromOurs: Array<{ reference: string; paidAt: string | null; customer: string; amount: number }>;
    statusDiffers: Array<{ reference: string; paidAt: string | null; customer: string; amount: number; ourStatus: string; accountId?: string | null; payer?: string }>;
    notAtPaystack: Array<{ reference: string; paidAt: string | null; amount: number; ourStatus: string }>;
  };
};

export type PayoutTransaction = { reference: string; paidAt: string | null; customer: string; channel: string; amount: number; fees: number; type: string; payer: string; accountId?: string | null };

const params = (f: FinanceFilters) => ({
  start: f.start,
  end: f.end,
  types: f.types?.length ? f.types.join(",") : undefined,
  channels: f.channels?.length ? f.channels.join(",") : undefined,
  account: f.account || undefined,
  q: f.q || undefined,
});

export const getFinanceReport = async (filters: FinanceFilters): Promise<FinanceReport> => {
  const response = await apiClient.get("/finance/report/", { params: params(filters) });
  return toCamelCaseDeep<FinanceReport>(response.data?.data ?? response.data);
};

/** The same report as a file (GET /finance/report/export/). */
export const downloadFinanceReport = async (filters: FinanceFilters, format: "xlsx" | "pdf"): Promise<Blob> => {
  const response = await apiClient.get<Blob>("/finance/report/export/", {
    params: { ...params(filters), format },
    responseType: "blob",
  });
  return response.data;
};

type PayoutFilters = { start: string; end: string; account: string };

export const getPayouts = async (f: PayoutFilters): Promise<PayoutsReport> => {
  const response = await apiClient.get("/finance/payouts/", { params: f });
  return toCamelCaseDeep<PayoutsReport>(response.data?.data ?? response.data);
};

export const getPayoutTransactions = async (id: number): Promise<PayoutTransaction[]> => {
  const response = await apiClient.get(`/finance/payouts/${id}/transactions/`);
  return toCamelCaseDeep<PayoutTransaction[]>(response.data?.data ?? []);
};

export const downloadPayouts = async (f: PayoutFilters, format: "xlsx" | "pdf"): Promise<Blob> => {
  const response = await apiClient.get<Blob>("/finance/payouts/export/", { params: { ...f, format }, responseType: "blob" });
  return response.data;
};

export type SimpleReportRow = {
  date: string;
  reference: string;
  member: string;
  paidByMember?: string;
  payerAccountId?: string | null;
  accountId?: string | null;
  membershipNumber: string;
  channel: string;
  amount: number;
  refunded: number;
};
export type SimpleReportSection = { rows: SimpleReportRow[]; count: number; amount: number; refunded: number; net: number };
export type SimpleReport = {
  filters: { start: string; end: string };
  annualSubscription: SimpleReportSection;
  teeTime: SimpleReportSection;
  total: { amount: number; refunded: number; net: number };
};

/** GET /finance/simple-report/: annual subscriptions and tee times only, with totals. */
export const getSimpleReport = async (f: { start: string; end: string }): Promise<SimpleReport> => {
  const response = await apiClient.get("/finance/simple-report/", { params: f });
  return toCamelCaseDeep<SimpleReport>(response.data?.data ?? response.data);
};

/** The same report as Excel or PDF (GET /finance/simple-report/export/). */
export const downloadSimpleReport = async (
  f: { start: string; end: string },
  format: "xlsx" | "pdf",
  kind: "annual_subscription" | "tee_time",
  totals = false,
): Promise<Blob> => {
  const response = await apiClient.get<Blob>("/finance/simple-report/export/", {
    params: { ...f, format, kind, totals: totals ? 1 : undefined },
    responseType: "blob",
  });
  return response.data;
};

type RevenueBucket = {
  code: string;
  label: string;
  gross: number;
  refunded: number;
  transactions: number;
  net: number;
};

type OperationsSales = {
  netRevenue: number;
  grossRevenue: number;
  refunds: number;
  annualMembers: number;
  annual: RevenueBucket;
  mix: RevenueBucket[];
};

export type TeeSheetAnalytics = {
  slots: number;
  capacity: number;
  reserved: number;
  bookedValue: number;
  confirmed: number;
  awaitingPayment: number;
  expiredPayment: number;
  cancelled: number;
  pastConfirmed: number;
  pastCheckedIn: number;
};

export type GolfOperationsAnalytics = {
  period: { start: string; end: string; historyCapped?: boolean };
  sales: OperationsSales;
  previous?: OperationsSales & { start: string; end: string };
  trend: {
    cadence: "day" | "month";
    points: Array<{ date: string; revenue: number; annual: number; teeTimes: number }>;
  };
  capacity: TeeSheetAnalytics;
  bands: Array<TeeSheetAnalytics & { weekday: number; timeSlot: string }>;
  play: {
    bookers: number;
    repeatBookers: number;
    clubRounds: number;
    completedRounds: number;
    bookingLinkedRounds: number;
    tournaments: number;
    confirmedTournamentEntries: number;
  };
  recommendations: Array<{ title: string; detail: string; href?: string; linkLabel?: string }>;
  flights?: Array<{
    firstId: string;
    firstName: string;
    secondId: string;
    secondName: string;
    sharedFlights: number;
    sharedDays: number;
    lastPlayDate: string;
    totalPairs: number;
  }>;
};

export async function getGolfOperationsAnalytics(period: Pick<FinanceFilters, "start" | "end">): Promise<GolfOperationsAnalytics> {
  const response = await apiClient.get("/finance/analytics/", { params: period });
  const report = toCamelCaseDeep<GolfOperationsAnalytics>(response.data?.data);
  if (
    !report?.period?.start || !report.period.end || !report.sales?.annual ||
    !Array.isArray(report.sales.mix) || !Array.isArray(report.trend?.points) ||
    !report.capacity || !Array.isArray(report.bands) || !report.play
  ) {
    throw new Error("The analytics report is incomplete. Try loading it again.");
  }
  return {
    ...report,
    recommendations: Array.isArray(report.recommendations) ? report.recommendations : [],
  };
}

export async function downloadOperationsAnalytics(
  period: Pick<FinanceFilters, "start" | "end">, format: "xlsx" | "pdf",
): Promise<Blob> {
  const response = await apiClient.get<Blob>("/finance/analytics/export/", {
    params: { ...period, format }, responseType: "blob",
  });
  return response.data;
}
