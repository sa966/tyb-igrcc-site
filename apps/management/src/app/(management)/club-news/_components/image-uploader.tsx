"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, GripVertical, ImagePlus, Loader2, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";

import { MAX_GALLERY_IMAGES, uploadClubNewsImage, type ClubNewsImage } from "@/api/agents/club-news";
import { getErrorMessage } from "@/lib/errors";
import { cn } from "@/lib/utils";

const ACCEPT = "image/jpeg,image/png,image/webp,image/gif";
const ACCEPTED_TYPES = new Set(ACCEPT.split(","));
const MAX_BYTES = 10 * 1024 * 1024;

function rejectReason(file: File): string | null {
  if (!ACCEPTED_TYPES.has(file.type)) return `${file.name}: only JPG, PNG, WebP or GIF images`;
  if (file.size > MAX_BYTES) return `${file.name}: larger than 10MB`;
  return null;
}

type Pending = { key: string; name: string; progress: number };

/** Uploads one file through the staff-only /club-news/media/ route (the
 *  server resizes to 1600px + 600px variants). */
function useImageUploads() {
  const [pending, setPending] = useState<Pending[]>([]);

  const upload = async (files: File[]): Promise<ClubNewsImage[]> => {
    const accepted: File[] = [];
    for (const file of files) {
      const reason = rejectReason(file);
      if (reason) toast.error(reason);
      else accepted.push(file);
    }
    const results = await Promise.all(
      accepted.map(async (file, i) => {
        const key = `${Date.now()}-${i}-${file.name}`;
        setPending((p) => [...p, { key, name: file.name, progress: 0 }]);
        try {
          const res = await uploadClubNewsImage(file, (progress) =>
            setPending((p) => p.map((x) => (x.key === key ? { ...x, progress } : x))),
          );
          return {
            url: res.url,
            thumb_url: res.thumb_url ?? null,
            width: res.width ?? null,
            height: res.height ?? null,
          } satisfies ClubNewsImage;
        } catch (error) {
          toast.error(getErrorMessage(error, `Couldn't upload ${file.name}`));
          return null;
        } finally {
          setPending((p) => p.filter((x) => x.key !== key));
        }
      }),
    );
    return results.filter((r): r is NonNullable<typeof r> => r !== null);
  };

  return { pending, upload };
}

function DropZone({
  multiple,
  disabled,
  onFiles,
  label,
  hint,
  className,
}: {
  multiple?: boolean;
  disabled?: boolean;
  onFiles: (files: File[]) => void;
  label: string;
  hint: string;
  className?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={disabled}
      onClick={() => !disabled && inputRef.current?.click()}
      onKeyDown={(e) => {
        if (!disabled && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          inputRef.current?.click();
        }
      }}
      onDragOver={(e) => {
        if (disabled || !e.dataTransfer.types.includes("Files")) return;
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        if (disabled || !e.dataTransfer.files.length) return;
        e.preventDefault();
        setOver(false);
        const files = Array.from(e.dataTransfer.files);
        onFiles(multiple ? files : files.slice(0, 1));
      }}
      className={cn(
        "flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border-2 border-dashed border-primary/20 bg-muted/30 p-5 text-center transition",
        over && "border-primary bg-primary/5",
        disabled && "cursor-not-allowed opacity-50",
        className,
      )}
    >
      <Upload className="h-5 w-5 text-muted-foreground" aria-hidden />
      <p className="text-sm font-medium text-foreground">{label}</p>
      <p className="text-xs text-muted-foreground">{hint}</p>
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        multiple={multiple}
        className="hidden"
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </div>
  );
}

function PendingRow({ items }: { items: Pending[] }) {
  if (!items.length) return null;
  return (
    <ul className="flex flex-col gap-1.5">
      {items.map((p) => (
        <li key={p.key} className="flex items-center gap-2 text-xs text-muted-foreground">
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
          <span className="truncate">{p.name}</span>
          <span className="ml-auto tabular-nums">{Math.round(p.progress * 100)}%</span>
        </li>
      ))}
    </ul>
  );
}

export function CoverUploader({
  url,
  onChange,
}: {
  url: string | null;
  onChange: (image: { url: string; thumb_url: string | null } | null) => void;
}) {
  const { pending, upload } = useImageUploads();
  const busy = pending.length > 0;

  const handle = async (files: File[]) => {
    const [img] = await upload(files.slice(0, 1));
    if (img) onChange({ url: img.url, thumb_url: img.thumb_url ?? null });
  };

  return (
    <div className="flex flex-col gap-2">
      {url ? (
        <div className="relative overflow-hidden rounded-xl border border-border">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt="Cover" className="aspect-video w-full object-cover" />
          <div className="absolute right-2 top-2 flex gap-1.5">
            <label className="inline-flex cursor-pointer items-center gap-1 rounded-md bg-black/60 px-2 py-1 text-xs font-medium text-white backdrop-blur">
              {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ImagePlus className="h-3.5 w-3.5" />}
              Replace
              <input
                type="file"
                accept={ACCEPT}
                className="hidden"
                disabled={busy}
                onChange={(e) => {
                  const files = Array.from(e.target.files ?? []);
                  e.target.value = "";
                  if (files.length) void handle(files);
                }}
              />
            </label>
            <button
              type="button"
              onClick={() => onChange(null)}
              className="inline-flex items-center gap-1 rounded-md bg-black/60 px-2 py-1 text-xs font-medium text-white backdrop-blur"
            >
              <Trash2 className="h-3.5 w-3.5" /> Remove
            </button>
          </div>
        </div>
      ) : (
        <DropZone
          disabled={busy}
          onFiles={(f) => void handle(f)}
          label={busy ? "Uploading…" : "Drop a cover image or click to choose"}
          hint="JPG, PNG, WebP or GIF up to 10MB · shown 16:9"
          className="aspect-video"
        />
      )}
      <PendingRow items={pending} />
    </div>
  );
}

export function GalleryUploader({
  images,
  onChange,
}: {
  images: ClubNewsImage[];
  onChange: (images: ClubNewsImage[]) => void;
}) {
  const { pending, upload } = useImageUploads();
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const room = MAX_GALLERY_IMAGES - images.length - pending.length;

  // Latest list at the time uploads finish (uploads are async).
  const imagesRef = useRef(images);
  useEffect(() => {
    imagesRef.current = images;
  }, [images]);

  const handle = async (files: File[]) => {
    if (room <= 0) {
      toast.error(`A gallery holds at most ${MAX_GALLERY_IMAGES} photos`);
      return;
    }
    if (files.length > room) toast.error(`Only ${room} more photo${room === 1 ? "" : "s"} fit — extra files were skipped`);
    const added = await upload(files.slice(0, room));
    if (added.length) onChange([...imagesRef.current, ...added].slice(0, MAX_GALLERY_IMAGES));
  };

  const move = (from: number, to: number) => {
    if (to < 0 || to >= images.length || from === to) return;
    const next = [...images];
    const [item] = next.splice(from, 1);
    next.splice(to, 0, item);
    onChange(next);
  };

  return (
    <div className="flex flex-col gap-3">
      {images.length ? (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {images.map((img, i) => (
            <li
              key={`${img.url}-${i}`}
              draggable
              onDragStart={(e) => {
                setDragIndex(i);
                e.dataTransfer.effectAllowed = "move";
              }}
              onDragOver={(e) => {
                if (dragIndex === null) return;
                e.preventDefault();
              }}
              onDrop={(e) => {
                if (dragIndex === null) return;
                e.preventDefault();
                move(dragIndex, i);
                setDragIndex(null);
              }}
              onDragEnd={() => setDragIndex(null)}
              className={cn(
                "group flex flex-col overflow-hidden rounded-lg border border-border bg-card",
                dragIndex === i && "opacity-40",
              )}
            >
              <div className="relative">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={img.thumb_url || img.url} alt={img.caption ?? `Photo ${i + 1}`} className="aspect-[4/3] w-full object-cover" />
                <span className="absolute left-1.5 top-1.5 inline-flex items-center gap-0.5 rounded bg-black/55 px-1 py-0.5 text-[10px] font-semibold text-white">
                  <GripVertical className="h-3 w-3" aria-hidden /> {i + 1}
                </span>
              </div>
              <div className="flex items-center gap-1 p-1.5">
                <input
                  value={img.caption ?? ""}
                  maxLength={200}
                  onChange={(e) =>
                    onChange(images.map((x, j) => (j === i ? { ...x, caption: e.target.value || null } : x)))
                  }
                  placeholder="Caption"
                  aria-label={`Caption for photo ${i + 1}`}
                  className="h-7 min-w-0 flex-1 rounded border border-transparent bg-transparent px-1.5 text-xs outline-none hover:border-border focus:border-primary/40"
                />
                <button type="button" aria-label="Move earlier" disabled={i === 0} onClick={() => move(i, i - 1)} className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30">
                  <ArrowLeft className="h-3.5 w-3.5" />
                </button>
                <button type="button" aria-label="Move later" disabled={i === images.length - 1} onClick={() => move(i, i + 1)} className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30">
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
                <button type="button" aria-label="Remove photo" onClick={() => onChange(images.filter((_, j) => j !== i))} className="rounded p-1 text-red-600 hover:bg-red-50">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      <PendingRow items={pending} />
      <DropZone
        multiple
        disabled={room <= 0}
        onFiles={(f) => void handle(f)}
        label={room > 0 ? "Drop photos or click to add" : "Gallery is full"}
        hint={`${images.length}/${MAX_GALLERY_IMAGES} photos · drag to reorder`}
      />
    </div>
  );
}
