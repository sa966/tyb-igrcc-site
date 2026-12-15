import path from 'node:path';
import fs from 'node:fs/promises';
import { UPLOAD_DIR } from '@/lib/paths';

const TYPES: Record<string, string> = { '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.mp4': 'video/mp4' };

/** Serves files from data/uploads. Only plain file names are allowed (no path traversal). */
export async function GET(req: Request, ctx: { params: Promise<{ file: string }> }) {
  const { file } = await ctx.params;
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$/.test(file)) return new Response('Not found', { status: 404 });
  const type = TYPES[path.extname(file).toLowerCase()];
  if (!type) return new Response('Not found', { status: 404 });
  try {
    const full = path.join(UPLOAD_DIR, file);
    const stat = await fs.stat(full);
    const buf = await fs.readFile(full);
    const range = req.headers.get('range');
    const headers: Record<string, string> = { 'Content-Type': type, 'Cache-Control': 'public, max-age=60, must-revalidate', 'Accept-Ranges': 'bytes' };
    if (range) {
      const m = /bytes=(\d*)-(\d*)/.exec(range);
      if (m) {
        const start = m[1] ? parseInt(m[1], 10) : 0;
        const end = m[2] ? Math.min(parseInt(m[2], 10), stat.size - 1) : stat.size - 1;
        if (start <= end && start < stat.size) {
          return new Response(new Uint8Array(buf.subarray(start, end + 1)), { status: 206, headers: { ...headers, 'Content-Range': `bytes ${start}-${end}/${stat.size}`, 'Content-Length': String(end - start + 1) } });
        }
      }
    }
    return new Response(new Uint8Array(buf), { headers: { ...headers, 'Content-Length': String(stat.size) } });
  } catch {
    return new Response('Not found', { status: 404 });
  }
}
