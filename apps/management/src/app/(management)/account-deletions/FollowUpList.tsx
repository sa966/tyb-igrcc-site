import { AlertTriangle } from "lucide-react";

/**
 * What restoring an account didn't undo (a cancelled Paystack subscription,
 * auto-renewal turned off, cleared booking reminders…), from the API's
 * `follow_up` list. Renders nothing when there's nothing to do.
 */
export function FollowUpList({ items, className }: { items: string[]; className?: string }) {
  if (!items.length) return null;
  return (
    <div className={`rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950 ${className ?? ""}`}>
      <p className="flex items-center gap-2 font-medium">
        <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden /> Needs follow-up
      </p>
      <ul className="mt-1 list-disc space-y-0.5 pl-6">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
