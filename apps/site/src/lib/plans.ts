import { backendConfigured, backendGet, pick, rec, str } from './backend';
import { getContent } from './store';
import type { Plan } from './plans.shared';

export type { Plan } from './plans.shared';

export function mapPlan(raw: unknown): Plan | null {
  const o = rec(raw);
  const id = str(o.id);
  if (!id) return null;
  const priceRaw = pick(o, 'final_price', 'finalPrice', 'base_price', 'basePrice');
  const price = priceRaw === undefined ? null : Number(priceRaw);
  const benefits = pick(o, 'benefits');
  return {
    id,
    name: str(pick(o, 'plan_name', 'planName', 'name')),
    type: str(pick(o, 'membership_type', 'membershipType')),
    description: str(o.description),
    months: Number(pick(o, 'duration_months', 'durationMonths') ?? 12) || 12,
    price: price !== null && Number.isFinite(price) ? price : null,
    benefits: Array.isArray(benefits) ? benefits.filter((b): b is string => typeof b === 'string' && b.trim() !== '') : [],
    previewOnly: false,
  };
}
/** Active plans, local preview choices when unconfigured, or null if a configured backend is unavailable. */
export async function getPlans(): Promise<Plan[] | null> {
  if (!backendConfigured()) {
    const c = await getContent();
    return c.membership.previewPlans.map((plan) => ({ ...plan, previewOnly: true }));
  }
  const r = await backendGet<unknown[]>('/memberships/public/plans/', 30);
  if (!r || !Array.isArray(r.data)) return null;
  return r.data.map(mapPlan).filter((p): p is Plan => p !== null && p.name !== '');
}
