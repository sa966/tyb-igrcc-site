import Image from 'next/image';
import { getContent } from '@/lib/store';
import { resolveMedia } from '@/lib/media';

/** A phone with a real app capture on its screen. */
export default async function PhoneMock({ id, sizes = '240px', className = '', children }: { id: string; sizes?: string; className?: string; children?: React.ReactNode }) {
  const c = await getContent();
  const m = resolveMedia(c.media, id);
  return (
    <div className={`phone ${className}`}>
      <div className="phone-screen">
        {m && <Image src={m.src} alt={m.alt} fill sizes={sizes} quality={75} style={{ objectFit: 'cover' }} />}
        {children}
      </div>
    </div>
  );
}
