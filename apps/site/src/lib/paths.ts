import path from 'node:path';

/** All writable state lives under DATA_DIR (default ./data). */
export const DATA_DIR = process.env.DATA_DIR ? path.resolve(process.env.DATA_DIR) : path.join(process.cwd(), 'data');
export const UPLOAD_DIR = path.join(DATA_DIR, 'uploads');
export const CONTENT_FILE = path.join(DATA_DIR, 'content.json');
export const SUBMISSIONS_FILE = path.join(DATA_DIR, 'submissions.json');
