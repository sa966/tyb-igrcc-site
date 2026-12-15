/**
 * The "new app look" switch (feature flag `ui_revamp`).
 *
 * The app decides once, when it opens, from the flags it already has; the
 * answer then holds for the whole session so nothing changes under the
 * player's thumb. Off: every component draws exactly what it drew before the
 * revamp (Inter, 16 pt corners, flat cards, the 36 pt back button).
 */
let revamp = false;

export function setUiRevamp(on: boolean): void {
  revamp = on;
}

export function isUiRevamp(): boolean {
  return revamp;
}

/** Width of the screen-header back button (and of the spacer that centres the title). */
export function backButtonSize(): number {
  return revamp ? 40 : 36;
}

/** Style for the title in a screen header: the serif at 19 in the new look. */
export function screenTitleStyle(color: string) {
  return revamp ? { color, fontSize: 19, fontWeight: "600" as const } : { color };
}
