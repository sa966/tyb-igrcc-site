import { isProduction } from "@tyb/config";

/**
 * Debug-only crash diagnostics: logs a stack for every rejection that
 * reaches a `.then()` with no rejection handler, and expands Error objects
 * passed to console.error. Patching Promise.prototype.then / console.error
 * is too invasive (and too noisy) for production builds, so it only
 * installs in __DEV__ or non-production environments.
 */
if (__DEV__ || !isProduction()) {
  const origThen: any = Promise.prototype.then;

  Promise.prototype.then = function (
    onFulfilled?: (value: any) => any,
    onRejected?: (reason: any) => any,
  ) {
    if (typeof onRejected !== "function") {
      return origThen.call(this, onFulfilled, (err: any) => {
        // Requests aborted on purpose (screen left, query superseded) aren't failures.
        if (err?.code === "ERR_CANCELED" || err?.name === "CanceledError") throw err;
        console.error(
          "TYB_UNHANDLED_STACK",
          err?.stack ?? (err instanceof Error ? err.message : String(err)),
        );
        throw err;
      });
    }
    return origThen.call(this, onFulfilled, onRejected);
  };

  const origError = console.error.bind(console);
  console.error = (...args: any[]) => {
    for (const a of args) {
      if (a instanceof Error) {
        origError("TYB_ERR_OBJ type=" + a.name + " msg=" + a.message + " stack=" + (a.stack ?? "none"));
        break;
      }
    }
    origError(...args);
  };
}
