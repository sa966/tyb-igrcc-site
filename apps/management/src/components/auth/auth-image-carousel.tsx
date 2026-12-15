'use client';

import { useEffect, useState } from 'react';
import Image from 'next/image';
import { cn } from '@/lib/utils';
import { APP_STRINGS } from '@/constants/app-strings';

interface AuthImage {
  src: string;
  alt: string;
  quote: string;
  author?: string;
}

const authImages: AuthImage[] = [
  {
    src: '/images/auth-bg1.jpeg',
    alt: 'Golf course at golden hour',
    quote: 'Precision meets passion on every fairway',
    author: APP_STRINGS.organizationFullName,
  },
  {
    src: '/images/auth-bg2.jpeg',
    alt: 'Golf course landscape',
    quote: 'Where champions are made',
    author: APP_STRINGS.organizationFullName,
  },
];

export function AuthImageCarousel() {
  const [currentIndex, setCurrentIndex] = useState(0);

  useEffect(() => {
    const interval = setInterval(() => {
      setCurrentIndex((prev) => (prev + 1) % authImages.length);
    }, 5000); // Rotate every 5 seconds

    return () => clearInterval(interval);
  }, []);

  const currentImage = authImages[currentIndex];

  return (
    <div className="relative h-full w-full overflow-hidden">
      {/* Image Container */}
      <div className="relative h-full w-full">
        {authImages.map((image, index) => (
          <div
            key={index}
            className={cn(
              'absolute inset-0 transition-opacity duration-1000 ease-in-out',
              index === currentIndex ? 'opacity-100 z-10' : 'opacity-0 z-0'
            )}
          >
            <div className="relative h-full w-full">
              <Image
                src={image.src}
                alt={image.alt}
                fill
                className="object-cover"
                priority={index === 0}
                sizes="50vw"
                quality={90}
              />
              {/* Overlay with gradient - Golf theme */}
              <div className="absolute inset-0 bg-gradient-to-br from-green-900/70 via-green-800/60 to-green-900/50" />
              <div className="absolute inset-0 bg-gradient-to-t from-black/40 via-transparent to-transparent" />
            </div>
          </div>
        ))}
      </div>

      {/* Content Overlay */}
      <div className="absolute inset-0 z-20 flex items-center justify-center p-12">
        <div className="text-center text-white">
          <blockquote className="mb-6 text-3xl font-light leading-relaxed drop-shadow-lg md:text-4xl lg:text-5xl">
            &ldquo;{currentImage.quote}&rdquo;
          </blockquote>
          {currentImage.author && (
            <p className="text-sm font-medium text-white/90 md:text-base lg:text-lg">
              — {currentImage.author}
            </p>
          )}
        </div>
      </div>

      {/* Indicators */}
      <div className="absolute bottom-8 left-1/2 z-30 flex -translate-x-1/2 gap-2">
        {authImages.map((_, index) => (
          <button
            key={index}
            onClick={() => setCurrentIndex(index)}
            className={cn(
              'h-1.5 rounded-full transition-all duration-300 hover:bg-white/80',
              index === currentIndex
                ? 'w-8 bg-white shadow-sm'
                : 'w-1.5 bg-white/50'
            )}
            aria-label={`Go to slide ${index + 1}`}
          />
        ))}
      </div>
    </div>
  );
}

