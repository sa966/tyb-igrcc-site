/** A photograph that lives with the club's backend (club news covers), in the same frame as the media-library photos. */
export default function RemoteImage({ src, alt = '', shape = 'soft', priority }: { src: string; alt?: string; shape?: 'soft' | 'none'; priority?: boolean }) {
  return (
    <div className={`shot ${shape === 'soft' ? 'shot-soft' : ''}`}>
      {src && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt={alt} loading={priority ? 'eager' : 'lazy'} decoding="async" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' }} />
      )}
    </div>
  );
}
