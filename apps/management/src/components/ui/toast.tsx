import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";
import { Toaster as SonnerToaster } from "sonner";

/** Small white toasts with a status icon: ✓ done, ✕ failed, ! warning, i info. */
export function Toaster() {
  return (
    <SonnerToaster
      position="bottom-right"
      gap={8}
      icons={{
        success: <CheckCircle2 className="size-4 text-emerald-600" />,
        error: <XCircle className="size-4 text-red-600" />,
        warning: <AlertTriangle className="size-4 text-amber-500" />,
        info: <Info className="size-4 text-sky-600" />,
        loading: <Loader2 className="size-4 animate-spin text-muted-foreground" />,
      }}
      toastOptions={{
        unstyled: true,
        classNames: {
          toast:
            "flex w-[356px] max-w-[calc(100vw-2rem)] items-start gap-2.5 rounded-lg border border-border bg-card px-3.5 py-3 text-sm text-foreground shadow-md",
          icon: "mt-0.5 flex shrink-0 items-center",
          content: "flex min-w-0 flex-1 flex-col gap-0.5",
          title: "font-medium leading-5",
          description: "text-xs leading-4 text-muted-foreground",
          actionButton: "ml-auto shrink-0 rounded-md bg-foreground px-2 py-1 text-xs font-medium text-background",
          cancelButton: "shrink-0 rounded-md px-2 py-1 text-xs text-muted-foreground hover:bg-muted",
          closeButton: "text-muted-foreground",
        },
      }}
    />
  );
}
