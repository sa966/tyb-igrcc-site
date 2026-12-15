import { Fragment, type ReactNode } from "react";

/**
 * Renders the staff-edited legal pages. The body is plain text, never HTML:
 *
 *   # Heading / ## Sub-heading / ### Minor heading
 *   - bullet  (or "* bullet")
 *   1. numbered item
 *   **bold**, and bare https:// links or email addresses become links
 *
 * Blank lines separate paragraphs. Everything is emitted as React text
 * nodes, so markup typed into the editor shows up literally and can't
 * inject anything into the page.
 */

type Block =
  | { kind: "h1" | "h2" | "h3"; text: string }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "p"; lines: string[] };

export function parseLegalText(body: string): Block[] {
  const blocks: Block[] = [];
  let para: string[] = [];
  let list: { kind: "ul" | "ol"; items: string[] } | null = null;

  const flush = () => {
    if (para.length) blocks.push({ kind: "p", lines: para });
    if (list) blocks.push(list);
    para = [];
    list = null;
  };

  for (const raw of body.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trimEnd();
    const trimmed = line.trim();
    if (!trimmed) {
      flush();
      continue;
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(trimmed);
    if (heading) {
      flush();
      const level = heading[1].length as 1 | 2 | 3;
      blocks.push({ kind: (`h${level}` as "h1" | "h2" | "h3"), text: heading[2] });
      continue;
    }
    const bullet = /^[-*•]\s+(.*)$/.exec(trimmed);
    const numbered = /^\d+[.)]\s+(.*)$/.exec(trimmed);
    if (bullet || numbered) {
      const kind = bullet ? "ul" : "ol";
      if (para.length) {
        blocks.push({ kind: "p", lines: para });
        para = [];
      }
      if (!list || list.kind !== kind) {
        if (list) blocks.push(list);
        list = { kind, items: [] };
      }
      list.items.push((bullet ?? numbered)![1]);
      continue;
    }
    if (list) {
      blocks.push(list);
      list = null;
    }
    para.push(trimmed);
  }
  flush();
  return blocks;
}

const INLINE = /(\*\*[^*]+\*\*|https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"]|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})/g;

function renderInline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let i = 0;
  for (const match of text.matchAll(INLINE)) {
    const token = match[0];
    const start = match.index ?? 0;
    if (start > last) out.push(text.slice(last, start));
    if (token.startsWith("**")) {
      out.push(<strong key={i++} className="font-semibold text-foreground">{token.slice(2, -2)}</strong>);
    } else if (/^https?:\/\//.test(token)) {
      out.push(
        <a key={i++} href={token} rel="noopener noreferrer nofollow" target="_blank" className="text-primary underline underline-offset-2">
          {token}
        </a>,
      );
    } else {
      out.push(
        <a key={i++} href={`mailto:${token}`} className="text-primary underline underline-offset-2">
          {token}
        </a>,
      );
    }
    last = start + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function LegalText({ body }: { body: string }) {
  const blocks = parseLegalText(body);
  return (
    <div className="space-y-4 text-[15px] leading-relaxed text-foreground/90">
      {blocks.map((block, index) => {
        switch (block.kind) {
          case "h1":
            return <h2 key={index} className="pt-4 text-xl font-semibold text-foreground first:pt-0">{renderInline(block.text)}</h2>;
          case "h2":
            return <h3 key={index} className="pt-2 text-lg font-semibold text-foreground">{renderInline(block.text)}</h3>;
          case "h3":
            return <h4 key={index} className="text-base font-semibold text-foreground">{renderInline(block.text)}</h4>;
          case "ul":
            return (
              <ul key={index} className="list-disc space-y-1.5 pl-6">
                {block.items.map((item, j) => <li key={j}>{renderInline(item)}</li>)}
              </ul>
            );
          case "ol":
            return (
              <ol key={index} className="list-decimal space-y-1.5 pl-6">
                {block.items.map((item, j) => <li key={j}>{renderInline(item)}</li>)}
              </ol>
            );
          default:
            return (
              <p key={index}>
                {block.lines.map((line, j) => (
                  <Fragment key={j}>
                    {j > 0 ? <br /> : null}
                    {renderInline(line)}
                  </Fragment>
                ))}
              </p>
            );
        }
      })}
    </div>
  );
}
