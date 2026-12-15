import type { Content } from './schema';

export type Resolved = { src: string; alt: string; id: string };
export const mediaUrl = (file: string) => `/media/${file}`;

export function resolveMedia(media: Content['media'], id: string): Resolved | null {
  if (!id) return null;
  const m = media.find((x) => x.id === id);
  return m ? { id: m.id, src: mediaUrl(m.file), alt: m.alt } : null;
}
