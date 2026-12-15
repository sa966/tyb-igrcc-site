import { redirect } from "next/navigation";

// Staff notifications for support requests carry action_url "/support/<id>";
// the inbox lives at /support-requests (/support is the public help page).
export default async function SupportRequestRedirect({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  redirect(`/support-requests/${encodeURIComponent(id)}`);
}
