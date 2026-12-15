import { Fragment, type ReactNode } from "react";

import type { RichBlock, RichDoc, RichInline, RichMark } from "@/api/agents/club-news";

import { isAllowedHref } from "./news-utils";

/*
 * Renders the sanitized RichDoc subset as React elements -- never as HTML
 * strings -- so nothing in a post body can inject markup. Unknown node types
 * render nothing; links only render as anchors for http(s)/mailto hrefs.
 */

function renderInline(node: RichInline, key: number): ReactNode {
  if (node.type === "hardBreak") return <br key={key} />;
  if (node.type !== "text" || typeof node.text !== "string") return null;
  let el: ReactNode = node.text;
  const marks: RichMark[] = Array.isArray(node.marks) ? node.marks : [];
  if (marks.some((m) => m.type === "bold")) el = <strong>{el}</strong>;
  if (marks.some((m) => m.type === "italic")) el = <em>{el}</em>;
  const link = marks.find((m): m is Extract<RichMark, { type: "link" }> => m.type === "link");
  if (link && typeof link.attrs?.href === "string" && isAllowedHref(link.attrs.href)) {
    el = (
      <a
        href={link.attrs.href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="font-medium text-primary underline underline-offset-2"
      >
        {el}
      </a>
    );
  }
  return <Fragment key={key}>{el}</Fragment>;
}

function renderInlines(content?: RichInline[]): ReactNode {
  return Array.isArray(content) ? content.map(renderInline) : null;
}

function renderBlock(block: RichBlock, key: number, depth: number): ReactNode {
  if (!block || typeof block !== "object" || depth > 6) return null;
  switch (block.type) {
    case "paragraph":
      return (
        <p key={key} className="leading-relaxed">
          {renderInlines(block.content)}
        </p>
      );
    case "heading":
      return block.attrs?.level === 3 ? (
        <h4 key={key} className="pt-1 text-[15px] font-bold">
          {renderInlines(block.content)}
        </h4>
      ) : (
        <h3 key={key} className="pt-2 text-lg font-bold">
          {renderInlines(block.content)}
        </h3>
      );
    case "bulletList":
    case "orderedList": {
      const items = Array.isArray(block.content) ? block.content : [];
      const children = items.map((li, i) => (
        <li key={i} className="space-y-1">
          {(Array.isArray(li?.content) ? li.content : []).map((b, j) => renderBlock(b, j, depth + 1))}
        </li>
      ));
      return block.type === "orderedList" ? (
        <ol key={key} start={block.attrs?.start ?? 1} className="list-decimal space-y-1 pl-5">
          {children}
        </ol>
      ) : (
        <ul key={key} className="list-disc space-y-1 pl-5">
          {children}
        </ul>
      );
    }
    case "blockquote":
      return (
        <blockquote key={key} className="space-y-2 border-l-4 border-primary/40 pl-3 italic text-muted-foreground">
          {(Array.isArray(block.content) ? block.content : []).map((b, j) => renderBlock(b, j, depth + 1))}
        </blockquote>
      );
    default:
      return null;
  }
}

export function RichDocView({ doc, className }: { doc?: RichDoc | null; className?: string }) {
  if (!doc || !Array.isArray(doc.content)) return null;
  return <div className={className ?? "space-y-3 text-sm text-foreground"}>{doc.content.map((b, i) => renderBlock(b, i, 0))}</div>;
}
