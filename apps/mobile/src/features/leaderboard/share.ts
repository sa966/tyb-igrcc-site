import { Platform, Share } from "react-native";
import { dialog } from "@tyb/ui-native";
import { describeError } from "../../lib/errors";
import { shareLinks } from "../../lib/app-links";

/** Public, no-login links on the web app (they open the app when installed):
 *  a casual round's spectator board and an event's live board. */
export function roundFollowUrl(roundId: string): string {
  return shareLinks.roundFollow(roundId);
}

export function eventBoardUrl(tournamentId: string): string {
  return shareLinks.eventBoard(tournamentId);
}

// expo-clipboard is a native module: load it lazily so an older binary
// without it just hides "Copy link" instead of crashing at import.
type ClipboardModule = { setStringAsync: (text: string) => Promise<boolean> };
let clipboard: ClipboardModule | null | undefined;
function loadClipboard(): ClipboardModule | null {
  if (clipboard !== undefined) return clipboard;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    clipboard = require("expo-clipboard") as ClipboardModule;
  } catch {
    clipboard = null;
  }
  return clipboard;
}

async function copyLink(url: string) {
  try {
    await loadClipboard()?.setStringAsync(url);
    dialog.alert("Link copied", "Paste it anywhere to share the live leaderboard.", undefined, { tone: "success" });
  } catch (e) {
    dialog.alert("Couldn't copy the link", describeError(e), undefined, { tone: "danger" });
  }
}

async function systemShare(title: string, message: string, url: string) {
  try {
    // iOS shows `url` as a rich link and `message` as text; Android ignores
    // `url`, so the link has to be inside the message there.
    await Share.share(
      Platform.OS === "ios" ? { title, message, url } : { title, message: `${message}\n${url}` },
      { dialogTitle: title, subject: title },
    );
  } catch (e) {
    dialog.alert("Couldn't open sharing", describeError(e), undefined, { tone: "danger" });
  }
}

/** Share sheet for a live leaderboard, with "Copy link" when available. */
export function shareLeaderboard({ title, message, url }: { title: string; message: string; url: string }) {
  if (!loadClipboard()) {
    void systemShare(title, message, url);
    return;
  }
  dialog.alert(
    "Share live leaderboard",
    "Anyone with the link can follow along — no app or login needed.",
    [
      { text: "Cancel", style: "cancel" },
      { text: "Copy link", onPress: () => void copyLink(url) },
      // Let the dialog finish closing first: iOS won't present the share
      // sheet over a modal that's still animating out.
      { text: "Share…", onPress: () => setTimeout(() => void systemShare(title, message, url), 320) },
    ],
  );
}
