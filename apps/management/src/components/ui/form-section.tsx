"use client";

type FormSectionProps = {
  title: string;
  description?: string;
  children: React.ReactNode;
};

export function FormSection({ title, description, children }: FormSectionProps) {
  return (
    <section data-overlay-form-group className="mb-10 rounded-lg border border-border bg-card p-5">
      <div className="relative z-10 flex flex-col gap-3">
        <header className="flex flex-col gap-1">
          <h3 className="text-sm font-semibold text-foreground">
            {title}
          </h3>
          {description ? (
            <p className="text-xs text-muted-foreground">{description}</p>
          ) : null}
        </header>
        <div className="relative">{children}</div>
      </div>
    </section>
  );
}
