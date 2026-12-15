import { NewsEditor } from "../_components/news-editor";

export default async function ClubNewsEditPage({ params }: { params: Promise<{ newsId: string }> }) {
  const { newsId } = await params;
  return <NewsEditor newsId={newsId} />;
}
