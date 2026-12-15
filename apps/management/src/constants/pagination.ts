/**
 * Pagination Constants
 * Default values for table pagination and data fetching
 */

export const PAGINATION = {
  // Default page sizes
  DEFAULT_PAGE_SIZE: 50,
  MIN_PAGE_SIZE: 1,
  MAX_PAGE_SIZE: 1000,
  
  // Page size options
  PAGE_SIZE_OPTIONS: [10, 25, 50, 100] as const,
  
  // Default page
  DEFAULT_PAGE: 1,
  MIN_PAGE: 1,
  
  // Infinite scroll defaults
  INFINITE_SCROLL_PAGE_SIZE: 20,
} as const;

/**
 * Query parameter keys
 */
export const QUERY_PARAMS = {
  PAGE: 'page',
  PAGE_SIZE: 'page_size',
  SORT_BY: 'sortBy',
  SORT_ORDER: 'sortOrder',
  REDIRECT_TO: 'redirectTo',
} as const;


export const MEMBERSHIP_STATUS = [
  // Only Active counts as a member in the app and for pricing.
  { label: "Active", value: "active" },
  { label: "New", value: "new" },
  { label: "Paid", value: "paid" },
  { label: "Expired", value: "expired" },
  { label: "Cancelled", value: "cancelled" },
  { label: "Suspended", value: "suspended" },   
  { label: "Unpaid", value: "unpaid" },   
  { label: "Rejected", value: "rejected" },   
  { label: "Incomplete", value: "incomplete" },
  { label: "Pending", value: "pending" },
  { label: "Outstanding", value: "outstanding" },
] as const;