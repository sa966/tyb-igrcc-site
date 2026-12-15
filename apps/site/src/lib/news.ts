import { backendConfigured, backendGet, pick, rec, str } from './backend';
import { getContent } from './store';

/** A club news post, as published from the admin. */
export type Post = {
  id: string;
  title: string;
  summary: string;
  body: string;
  category: string;
  postType: string;
  image: string;
  thumb: string;
  pinned: boolean;
  publishedAt: string;
  location: string;
  previewOnly: boolean;
};

const previewPostId = '3c0352a4-6555-4870-9c10-a260bb99354f';

async function localPreviewPost(): Promise<Post> {
  const p = (await getContent()).newsPage.previewPost;
  return {
    id: previewPostId,
    title: p.title,
    summary: p.summary,
    body: p.body,
    category: p.category,
    postType: 'announcement',
    image: p.imageUrl,
    thumb: p.imageUrl,
    pinned: false,
    publishedAt: p.publishedAt,
    location: '',
    previewOnly: true,
  };
}

export function mapPost(raw: unknown): Post | null {
  const o = rec(raw);
  const id = str(o.id);
  if (!id) return null;
  return {
    id,
    title: str(o.title),
    summary: str(o.summary),
    body: str(o.body),
    category: str(o.category),
    postType: str(pick(o, 'post_type', 'postType')),
    image: str(pick(o, 'image_url', 'imageUrl')),
    thumb: str(pick(o, 'image_thumb_url', 'imageThumbUrl')),
    pinned: Boolean(pick(o, 'is_pinned', 'isPinned')),
    publishedAt: str(pick(o, 'published_at', 'publishedAt')),
    location: str(o.location),
    previewOnly: false,
  };
}

/** Published posts, pinned first then newest. `ok` is false when the backend could not be reached. */
export async function listPosts(size = 24, page = 1): Promise<{ posts: Post[]; ok: boolean }> {
  if (!backendConfigured()) {
    const post = await localPreviewPost();
    return { posts: [post].slice(Math.max(0, (page - 1) * size), page * size), ok: true };
  }
  const r = await backendGet<unknown[]>(`/public/news/?page=${page}&page_size=${size}`, 30);
  if (!r || !Array.isArray(r.data)) return { posts: [], ok: false };
  return { posts: r.data.map(mapPost).filter((p): p is Post => p !== null), ok: true };
}

export async function getPost(id: string): Promise<Post | null> {
  if (!/^[A-Za-z0-9-]{1,64}$/.test(id)) return null;
  if (!backendConfigured()) return id === previewPostId ? localPreviewPost() : null;
  const r = await backendGet<unknown>(`/public/news/${id}/`, 30);
  return r ? mapPost(r.data) : null;
}

export const postDate = (p: Pick<Post, 'publishedAt'>) => {
  const d = new Date(p.publishedAt);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Africa/Lagos' });
};

export type Block = { type: 'p' | 'h' | 'quote'; text: string };
/** Plain text body: blank lines separate paragraphs, "## " starts a heading, "> " a quotation. */
export function parseBody(body: string): Block[] {
  return body
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean)
    .map((b): Block => (b.startsWith('## ') ? { type: 'h', text: b.slice(3) } : b.startsWith('> ') ? { type: 'quote', text: b.slice(2) } : { type: 'p', text: b }));
}
