/**
 * Branded PDF export. Every PDF carries the club header (TYB logo plus the
 * tournament's own uploaded logos on a deep-green band with a gold rule), a
 * summary line, a striped table and a page footer. Client-side only: jspdf and
 * jspdf-autotable load on first export.
 */

type Rgb = [number, number, number];

const BRAND: Rgb = [18, 53, 36];
const GOLD: Rgb = [224, 179, 85];
const INK: Rgb = [28, 38, 32];
const MUTED: Rgb = [110, 122, 112];
const STRIPE: Rgb = [244, 247, 243];
const RULE: Rgb = [220, 226, 220];

const CLUB_NAME = "TYB International Golf & Country Club";
const BAND_HEIGHT = 92;
const LOGO_BOX = 52;

export interface PdfOptions {
  /** Shown big on the band, e.g. the tournament name. */
  heading?: string;
  /** Uploaded tournament logos (URLs), drawn on the band beside the TYB mark. */
  logos?: string[];
  /** Columns to leave out of the PDF (the CSV keeps them). */
  hideColumns?: string[];
  /** Column order; anything not listed follows. */
  columnOrder?: string[];
}

interface LoadedImage {
  data: string;
  width: number;
  height: number;
}

/** Fetches an image and re-encodes it as PNG (jsPDF cannot read webp/svg). Null when it can't be loaded. */
async function loadImage(url: string): Promise<LoadedImage | null> {
  try {
    const absolute = new URL(url, window.location.origin).toString();
    const res = await fetch(absolute, { credentials: "omit" });
    if (!res.ok) return null;
    const blob = await res.blob();
    const objectUrl = URL.createObjectURL(blob);
    try {
      const img = await new Promise<HTMLImageElement>((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = () => reject(new Error("image failed to decode"));
        el.src = objectUrl;
      });
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth || 1;
      canvas.height = img.naturalHeight || 1;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.drawImage(img, 0, 0);
      return { data: canvas.toDataURL("image/png"), width: canvas.width, height: canvas.height };
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
  } catch {
    return null;
  }
}

/** Tournament logo URLs from its `sponsorships` ([{ label, image_url }]), in display order. */
export function tournamentLogoUrls(sponsorships: unknown): string[] {
  if (!Array.isArray(sponsorships)) return [];
  const urls: string[] = [];
  for (const entry of sponsorships) {
    if (!entry || typeof entry !== "object") continue;
    const e = entry as Record<string, unknown>;
    const url = String(e.image_url ?? e.imageUrl ?? "").trim();
    if (url && !urls.includes(url)) urls.push(url);
  }
  return urls;
}

function today(): string {
  return new Date().toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export async function downloadPdf(
  fileName: string,
  title: string,
  records: Array<Record<string, unknown>>,
  subtitle?: string,
  options: PdfOptions = {},
): Promise<void> {
  const [{ default: JsPdf }, { default: autoTable }] = await Promise.all([
    import("jspdf"),
    import("jspdf-autotable"),
  ]);

  const hidden = new Set(options.hideColumns ?? []);
  const found = [...new Set(records.flatMap((r) => Object.keys(r)))].filter((h) => !hidden.has(h));
  const order = options.columnOrder ?? [];
  const headers = [...order.filter((h) => found.includes(h)), ...found.filter((h) => !order.includes(h))];

  const doc = new JsPdf({ orientation: headers.length > 6 ? "landscape" : "portrait", unit: "pt", format: "a4" });
  const pageW = doc.internal.pageSize.getWidth();
  const pageH = doc.internal.pageSize.getHeight();
  const margin = 40;

  const [clubLogo, ...eventLogos] = await Promise.all([
    loadImage("/logo.png"),
    ...(options.logos ?? []).slice(0, 4).map((u) => loadImage(u)),
  ]);

  /** Draws a logo inside a white rounded tile, scaled to fit without distortion. */
  const drawLogo = (img: LoadedImage, x: number, y: number) => {
    doc.setFillColor(255, 255, 255);
    doc.roundedRect(x, y, LOGO_BOX, LOGO_BOX, 8, 8, "F");
    const pad = 5;
    const scale = Math.min((LOGO_BOX - pad * 2) / img.width, (LOGO_BOX - pad * 2) / img.height);
    const w = img.width * scale;
    const h = img.height * scale;
    doc.addImage(img.data, "PNG", x + (LOGO_BOX - w) / 2, y + (LOGO_BOX - h) / 2, w, h);
  };

  // ── Header band (first page) ──────────────────────────────────────────
  doc.setFillColor(...BRAND);
  doc.rect(0, 0, pageW, BAND_HEIGHT, "F");
  doc.setFillColor(...GOLD);
  doc.rect(0, BAND_HEIGHT, pageW, 3, "F");

  const logoY = (BAND_HEIGHT - LOGO_BOX) / 2;
  let textX = margin;
  if (clubLogo) {
    drawLogo(clubLogo, margin, logoY);
    textX = margin + LOGO_BOX + 16;
  }
  const logos = eventLogos.filter((l): l is LoadedImage => Boolean(l));
  const logosWidth = logos.length * (LOGO_BOX + 10) - (logos.length ? 10 : 0);
  logos.forEach((img, i) => drawLogo(img, pageW - margin - logosWidth + i * (LOGO_BOX + 10), logoY));

  const maxText = pageW - margin - logosWidth - textX - (logos.length ? 16 : 0);
  doc.setFont("helvetica", "bold");
  doc.setTextColor(255, 255, 255);
  doc.setFontSize(8);
  doc.text(CLUB_NAME.toUpperCase(), textX, 30, { charSpace: 1 });
  doc.setFontSize(options.heading && options.heading.length > 32 ? 15 : 19);
  const heading = doc.splitTextToSize(options.heading || title, maxText).slice(0, 2);
  doc.text(heading, textX, 52);
  if (options.heading) {
    doc.setFont("helvetica", "normal");
    doc.setFontSize(11);
    doc.setTextColor(...GOLD);
    doc.text(title, textX, 52 + heading.length * 18);
  }

  // ── Summary line ──────────────────────────────────────────────────────
  const summaryY = BAND_HEIGHT + 30;
  doc.setFont("helvetica", "bold");
  doc.setFontSize(10);
  doc.setTextColor(...INK);
  doc.text(`${records.length} ${records.length === 1 ? "entry" : "entries"}`, margin, summaryY);
  doc.setFont("helvetica", "normal");
  doc.setTextColor(...MUTED);
  const meta = [subtitle, `Generated ${today()}`].filter(Boolean).join("  ·  ");
  doc.text(meta, pageW - margin, summaryY, { align: "right" });

  autoTable(doc, {
    startY: summaryY + 14,
    margin: { left: margin, right: margin, top: 44, bottom: 44 },
    head: [headers],
    body: records.map((r) => headers.map((h) => (r[h] == null ? "" : String(r[h])))),
    theme: "plain",
    styles: { font: "helvetica", fontSize: 9, cellPadding: { top: 6, bottom: 6, left: 8, right: 8 }, textColor: INK, lineColor: RULE, lineWidth: 0 },
    headStyles: { fillColor: BRAND, textColor: [255, 255, 255], fontStyle: "bold", fontSize: 8.5 },
    alternateRowStyles: { fillColor: STRIPE },
    columnStyles: { 0: { fontStyle: "bold" } },
    didDrawCell: (data) => {
      // Hairline under every body row.
      if (data.section === "body") {
        doc.setDrawColor(...RULE);
        doc.setLineWidth(0.4);
        doc.line(data.cell.x, data.cell.y + data.cell.height, data.cell.x + data.cell.width, data.cell.y + data.cell.height);
      }
    },
    didDrawPage: (data) => {
      // Later pages get a slim brand band so the document stays recognisable.
      if (data.pageNumber > 1) {
        doc.setFillColor(...BRAND);
        doc.rect(0, 0, pageW, 24, "F");
        doc.setFillColor(...GOLD);
        doc.rect(0, 24, pageW, 2, "F");
        doc.setFont("helvetica", "bold");
        doc.setFontSize(8);
        doc.setTextColor(255, 255, 255);
        doc.text(`${options.heading || CLUB_NAME}  ·  ${title}`, margin, 16);
      }
    },
  });

  // ── Footer on every page ──────────────────────────────────────────────
  const pages = doc.getNumberOfPages();
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i);
    doc.setDrawColor(...RULE);
    doc.setLineWidth(0.6);
    doc.line(margin, pageH - 32, pageW - margin, pageH - 32);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(...MUTED);
    doc.text(CLUB_NAME, margin, pageH - 18);
    doc.text(`Page ${i} of ${pages}`, pageW - margin, pageH - 18, { align: "right" });
  }

  doc.save(`${fileName}-${new Date().toISOString().slice(0, 10)}.pdf`);
}
