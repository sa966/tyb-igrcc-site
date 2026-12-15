type ArrayCandidate<T> =
  | T[]
  | {
      data?: T[];
      items?: T[];
      results?: T[];
      [key: string]: unknown;
    };

export function extractArray<T>(payload: ArrayCandidate<T> | undefined, fallbackKeys: string[] = []): T[] {
  if (!payload) return [];
  if (Array.isArray(payload)) return payload as T[];

  if (Array.isArray(payload.data)) return payload.data as T[];
  if (Array.isArray(payload.items)) return payload.items as T[];
  if (Array.isArray(payload.results)) return payload.results as T[];

  for (const key of fallbackKeys) {
    const value = (payload as Record<string, unknown>)[key];
    if (Array.isArray(value)) {
      return value as T[];
    }
  }

  return [];
}

export function extractSingle<T>(payload: unknown, fallbackKeys: string[] = []): T | null {
  if (!payload || typeof payload !== 'object') return null;

  const candidate = payload as Record<string, unknown>;

  if (candidate.data && typeof candidate.data === 'object') {
    return candidate.data as T;
  }

  for (const key of fallbackKeys) {
    if (candidate[key] && typeof candidate[key] === 'object') {
      return candidate[key] as T;
    }
  }

  return null;
}

export function extractTotal(payload: unknown): number | undefined {
  if (!payload || typeof payload !== 'object') return undefined;
  const candidate = payload as Record<string, unknown>;

  if (typeof candidate.total === 'number') return candidate.total;
  if (typeof candidate.count === 'number') return candidate.count;
  if (typeof candidate.totalCount === 'number') return candidate.totalCount;

  return undefined;
}

export function extractPagination(payload: unknown): { page?: number; pageSize?: number } {
  if (!payload || typeof payload !== 'object') return {};
  const candidate = payload as Record<string, unknown>;

  return {
    page:
      typeof candidate.page === 'number'
        ? candidate.page
        : typeof candidate.currentPage === 'number'
        ? candidate.currentPage
        : undefined,
    pageSize:
      typeof candidate.pageSize === 'number'
        ? candidate.pageSize
        : typeof candidate.perPage === 'number'
        ? candidate.perPage
        : undefined,
  };
}


