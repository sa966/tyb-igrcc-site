import { SupportRequestDetailClient } from "./SupportRequestDetailClient";

export default async function SupportRequestDetailPage({
  params,
}: {
  params: Promise<{ requestId: string }>;
}) {
  const { requestId } = await params;
  return <SupportRequestDetailClient requestId={requestId} />;
}
