/**
 * Imperative dialog API with the same shape as React Native's `Alert.alert`
 * (title, message, buttons), rendered by `<DialogHost />` as the app's own
 * themed dialog instead of the OS alert. Screens migrate by swapping
 * `Alert.alert(...)` for `dialog.alert(...)`.
 */

export type DialogButtonStyle = "default" | "cancel" | "destructive";
export type DialogTone = "info" | "success" | "warning" | "danger";

export interface DialogButton {
  text: string;
  style?: DialogButtonStyle;
  onPress?: () => void;
}

export interface DialogOptions {
  /** Icon + accent colour at the top of the dialog. */
  tone?: DialogTone;
  /** Back button / backdrop tap closes it (as the cancel button). Default true. */
  cancelable?: boolean;
}

export interface DialogRequest {
  id: number;
  title: string;
  message?: string;
  buttons: DialogButton[];
  options: DialogOptions;
}

type Listener = (queue: DialogRequest[]) => void;

let queue: DialogRequest[] = [];
let nextId = 1;
const listeners = new Set<Listener>();
let pendingAction: (() => void) | null = null;

function emit() {
  listeners.forEach((l) => l(queue));
}

export function subscribeDialogs(listener: Listener): () => void {
  listeners.add(listener);
  listener(queue);
  return () => {
    listeners.delete(listener);
  };
}

/**
 * Removes a dialog and defers the pressed button's handler until the dialog
 * has fully animated out (see `flushPendingDialogAction`). Running it now,
 * while the underlying React Native <Modal> is still presented, deadlocks a
 * handler that opens another native modal — image picker, share sheet,
 * another dialog — and freezes the app on iOS.
 */
export function resolveDialog(id: number, button?: DialogButton) {
  queue = queue.filter((d) => d.id !== id);
  pendingAction = button?.onPress ?? null;
  emit();
}

/** Runs the last resolved button's handler, once its dialog has closed. */
export function flushPendingDialogAction() {
  const action = pendingAction;
  pendingAction = null;
  action?.();
}

export const dialog = {
  /** Drop-in for `Alert.alert(title, message, buttons)`. */
  alert(title: string, message?: string, buttons?: DialogButton[], options: DialogOptions = {}) {
    queue = [
      ...queue,
      {
        id: nextId++,
        title,
        message,
        buttons: buttons && buttons.length > 0 ? buttons : [{ text: "OK" }],
        options,
      },
    ];
    emit();
  },

  /** Ask a yes/no question; resolves true when confirmed. */
  confirm({
    title,
    message,
    confirmText = "OK",
    cancelText = "Cancel",
    destructive = false,
    tone,
  }: {
    title: string;
    message?: string;
    confirmText?: string;
    cancelText?: string;
    destructive?: boolean;
    tone?: DialogTone;
  }): Promise<boolean> {
    return new Promise((resolve) => {
      dialog.alert(
        title,
        message,
        [
          { text: cancelText, style: "cancel", onPress: () => resolve(false) },
          { text: confirmText, style: destructive ? "destructive" : "default", onPress: () => resolve(true) },
        ],
        { tone: tone ?? (destructive ? "danger" : undefined) },
      );
    });
  },
};
