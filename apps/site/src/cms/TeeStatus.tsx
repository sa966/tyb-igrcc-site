'use client';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

export default function TeeStatus({ id, status }: { id: string; status: 'new' | 'confirmed' | 'declined' }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  async function set(next: string) {
    setBusy(true);
    await fetch('/api/cms/tee', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, status: next }) });
    setBusy(false);
    router.refresh();
  }
  return (
    <label className="c-sel">
      <span className="sr-only">Status</span>
      <select className="c-input sm" value={status} disabled={busy} onChange={(e) => void set(e.target.value)}>
        <option value="new">New</option>
        <option value="confirmed">Confirmed</option>
        <option value="declined">Declined</option>
      </select>
    </label>
  );
}
