"use client";

import { useState } from "react";
import { EditorContent, useEditor, useEditorState, type Editor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  Bold,
  Heading2,
  Heading3,
  Italic,
  Link2,
  Link2Off,
  List,
  ListOrdered,
  Pilcrow,
  Quote,
  Redo2,
  Undo2,
} from "lucide-react";

import type { RichDoc } from "@/api/agents/club-news";
import { cn } from "@/lib/utils";

import { isAllowedHref } from "./news-utils";

/*
 * WYSIWYG restricted to what the API keeps: h2/h3, paragraphs, bold, italic,
 * bullet/numbered lists, links (http/https/mailto), blockquote and hard
 * breaks. Every other StarterKit extension is switched off so the editor
 * can't produce content the server would strip. The server still sanitizes
 * whatever arrives -- this is a UX guard, not the security boundary.
 */

const ALLOWED_PROTOCOLS = ["http", "https", "mailto"];

const extensions = [
  StarterKit.configure({
    heading: { levels: [2, 3] },
    code: false,
    codeBlock: false,
    strike: false,
    underline: false,
    horizontalRule: false,
    link: {
      openOnClick: false,
      autolink: true,
      linkOnPaste: true,
      defaultProtocol: "https",
      protocols: ALLOWED_PROTOCOLS,
      isAllowedUri: (url) => isAllowedHref(url),
      shouldAutoLink: (url) => isAllowedHref(url) || isAllowedHref(`https://${url}`),
      HTMLAttributes: { rel: "noopener noreferrer nofollow", target: "_blank" },
    },
  }),
];

/** Bare "example.com" -> https://, "a@b.com" -> mailto:. */
function normalizeHref(raw: string): string {
  const value = raw.trim();
  if (!value) return value;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value)) return value;
  if (/^[^\s@/]+@[^\s@/]+\.[^\s@/]+$/.test(value)) return `mailto:${value}`;
  return `https://${value}`;
}

function ToolbarButton({
  label,
  active,
  disabled,
  onClick,
  children,
}: {
  label: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={active}
      disabled={disabled}
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
      className={cn(
        "inline-flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition hover:bg-muted hover:text-foreground disabled:opacity-40",
        active && "bg-primary/10 text-primary",
      )}
    >
      {children}
    </button>
  );
}

function Toolbar({ editor, onLink }: { editor: Editor; onLink: () => void }) {
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e.isActive("bold"),
      italic: e.isActive("italic"),
      h2: e.isActive("heading", { level: 2 }),
      h3: e.isActive("heading", { level: 3 }),
      paragraph: e.isActive("paragraph"),
      bullet: e.isActive("bulletList"),
      ordered: e.isActive("orderedList"),
      quote: e.isActive("blockquote"),
      link: e.isActive("link"),
      canUndo: e.can().undo(),
      canRedo: e.can().redo(),
    }),
  });
  const chain = () => editor.chain().focus();
  return (
    <div className="flex flex-wrap items-center gap-0.5 border-b border-border px-1.5 py-1">
      <ToolbarButton label="Paragraph" active={state.paragraph} onClick={() => chain().setParagraph().run()}>
        <Pilcrow className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label="Heading" active={state.h2} onClick={() => chain().toggleHeading({ level: 2 }).run()}>
        <Heading2 className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label="Subheading" active={state.h3} onClick={() => chain().toggleHeading({ level: 3 }).run()}>
        <Heading3 className="h-4 w-4" />
      </ToolbarButton>
      <span className="mx-1 h-5 w-px bg-border" aria-hidden />
      <ToolbarButton label="Bold" active={state.bold} onClick={() => chain().toggleBold().run()}>
        <Bold className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label="Italic" active={state.italic} onClick={() => chain().toggleItalic().run()}>
        <Italic className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label={state.link ? "Edit link" : "Add link"} active={state.link} onClick={onLink}>
        <Link2 className="h-4 w-4" />
      </ToolbarButton>
      {state.link ? (
        <ToolbarButton label="Remove link" onClick={() => chain().extendMarkRange("link").unsetLink().run()}>
          <Link2Off className="h-4 w-4" />
        </ToolbarButton>
      ) : null}
      <span className="mx-1 h-5 w-px bg-border" aria-hidden />
      <ToolbarButton label="Bulleted list" active={state.bullet} onClick={() => chain().toggleBulletList().run()}>
        <List className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label="Numbered list" active={state.ordered} onClick={() => chain().toggleOrderedList().run()}>
        <ListOrdered className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label="Quote" active={state.quote} onClick={() => chain().toggleBlockquote().run()}>
        <Quote className="h-4 w-4" />
      </ToolbarButton>
      <span className="mx-1 h-5 w-px bg-border" aria-hidden />
      <ToolbarButton label="Undo" disabled={!state.canUndo} onClick={() => chain().undo().run()}>
        <Undo2 className="h-4 w-4" />
      </ToolbarButton>
      <ToolbarButton label="Redo" disabled={!state.canRedo} onClick={() => chain().redo().run()}>
        <Redo2 className="h-4 w-4" />
      </ToolbarButton>
    </div>
  );
}

export function RichTextEditor({
  initialValue,
  onChange,
  placeholder = "Write the full story…",
}: {
  /** Only read on mount: remount (key) the editor to load another document. */
  initialValue: RichDoc | null;
  onChange: (doc: RichDoc) => void;
  placeholder?: string;
}) {
  const [linkDraft, setLinkDraft] = useState<string | null>(null);
  const [linkError, setLinkError] = useState<string | null>(null);

  const editor = useEditor({
    extensions,
    content: initialValue && Array.isArray(initialValue.content) && initialValue.content.length > 0 ? initialValue : "",
    immediatelyRender: false,
    editorProps: {
      attributes: {
        "aria-label": "Article body",
        "data-placeholder": placeholder,
        class: cn(
          "min-h-[220px] px-4 py-3 text-sm leading-relaxed text-foreground outline-none",
          "[&_p]:my-2 [&_h2]:mt-4 [&_h2]:mb-2 [&_h2]:text-xl [&_h2]:font-bold [&_h3]:mt-3 [&_h3]:mb-1.5 [&_h3]:text-base [&_h3]:font-bold",
          "[&_ul]:my-2 [&_ul]:list-disc [&_ul]:pl-6 [&_ol]:my-2 [&_ol]:list-decimal [&_ol]:pl-6 [&_li_p]:my-0.5",
          "[&_blockquote]:my-2 [&_blockquote]:border-l-4 [&_blockquote]:border-primary/40 [&_blockquote]:pl-3 [&_blockquote]:italic [&_blockquote]:text-muted-foreground",
          "[&_a]:text-primary [&_a]:underline [&_a]:underline-offset-2",
        ),
      },
    },
    onUpdate: ({ editor: e }) => onChange(e.getJSON() as RichDoc),
  });

  const openLink = () => {
    if (!editor) return;
    const current = editor.getAttributes("link").href as string | undefined;
    setLinkDraft(current ?? "");
    setLinkError(null);
  };

  const applyLink = () => {
    if (!editor || linkDraft === null) return;
    const href = normalizeHref(linkDraft);
    if (!href) {
      editor.chain().focus().extendMarkRange("link").unsetLink().run();
      setLinkDraft(null);
      return;
    }
    if (!isAllowedHref(href)) {
      setLinkError("Links must start with http://, https:// or mailto:");
      return;
    }
    const chain = editor.chain().focus().extendMarkRange("link");
    if (editor.state.selection.empty && !editor.isActive("link")) {
      // No selection: insert the URL itself as the link text.
      chain.insertContent({ type: "text", text: href.replace(/^mailto:/i, ""), marks: [{ type: "link", attrs: { href } }] }).run();
    } else {
      chain.setLink({ href }).run();
    }
    setLinkDraft(null);
    setLinkError(null);
  };

  return (
    <div className="overflow-hidden rounded-xl border border-primary/15 bg-card focus-within:ring-2 focus-within:ring-ring">
      {editor ? <Toolbar editor={editor} onLink={openLink} /> : <div className="h-10 border-b border-border" />}
      {linkDraft !== null ? (
        <div className="flex flex-col gap-1 border-b border-border bg-muted/40 px-3 py-2">
          <div className="flex items-center gap-2">
            <input
              autoFocus
              type="text"
              inputMode="url"
              value={linkDraft}
              onChange={(e) => {
                setLinkDraft(e.target.value);
                setLinkError(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  applyLink();
                } else if (e.key === "Escape") {
                  e.preventDefault();
                  setLinkDraft(null);
                }
              }}
              placeholder="https://… or someone@example.com"
              aria-label="Link address"
              className="h-8 flex-1 rounded-md border border-primary/20 bg-card px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <button type="button" onClick={applyLink} className="h-8 rounded-md bg-primary px-3 text-xs font-semibold text-primary-foreground">
              Apply
            </button>
            <button type="button" onClick={() => setLinkDraft(null)} className="h-8 rounded-md px-2 text-xs text-muted-foreground hover:bg-muted">
              Cancel
            </button>
          </div>
          {linkError ? <p className="text-xs text-red-600">{linkError}</p> : null}
        </div>
      ) : null}
      <div className="relative">
        {editor?.isEmpty ? (
          <p className="pointer-events-none absolute left-4 top-3 text-sm text-muted-foreground" aria-hidden>
            {placeholder}
          </p>
        ) : null}
        <EditorContent editor={editor} />
      </div>
    </div>
  );
}
