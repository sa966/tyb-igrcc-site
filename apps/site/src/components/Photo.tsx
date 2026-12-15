import Image from 'next/image';
import { getContent } from '@/lib/store';
import { resolveMedia } from '@/lib/media';

type Props = {
  id: string;
  shape?: 'circle' | 'soft' | 'none';
  sizes?: string;
  priority?: boolean;
  className?: string;
  style?: React.CSSProperties;
  alt?: string;
};

/** A photograph from the media library, with the club's quiet colour grade. Missing images render a calm placeholder. */
export default async function Photo({ id, shape = 'soft', sizes = '100vw', priority, className = '', style, alt }: Props) {
  const c = await getContent();
  const m = resolveMedia(c.media, id);
  return (
    <div className={`shot ${shape === 'circle' ? 'shot-circle' : shape === 'soft' ? 'shot-soft' : ''} ${className}`} style={style}>
      {m && (
        <Image src={m.src} alt={alt ?? m.alt} fill sizes={sizes} priority={priority} quality={75} style={{ objectFit: 'cover' }} />
      )}
    </div>
  );
}
