/** A membership plan, either published by the admin or shown as local preview data. */
export type Plan = { id: string; name: string; type: string; description: string; months: number; price: number | null; benefits: string[]; previewOnly: boolean };

export const naira = (n: number) => `₦${Math.round(n).toLocaleString('en-NG')}`;
export const per = (months: number) => (months === 12 ? 'per year' : months === 1 ? 'per month' : `per ${months} months`);
