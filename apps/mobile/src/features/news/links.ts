import { Linking } from "react-native";
import { dialog } from "@tyb/ui-native";
import { linkDestination, safeLink } from "./format";

/** Open a link from a news post. Only http(s)/mailto are allowed, and the
 *  player confirms before leaving the app. Anything else is ignored. */
export async function openNewsLink(href: string | null | undefined): Promise<void> {
  const url = safeLink(href);
  if (!url) return;
  const isMail = /^mailto:/i.test(url);
  const ok = await dialog.confirm({
    title: isMail ? "Send an email?" : "Open external link?",
    message: isMail
      ? `This opens your mail app to write to ${linkDestination(url)}.`
      : `This opens ${linkDestination(url)} outside the TYB Golf app.`,
    confirmText: isMail ? "Open mail" : "Open",
    tone: "info",
  });
  if (!ok) return;
  try {
    await Linking.openURL(url);
  } catch {
    dialog.alert("Couldn't open link", "No app on this device can open it.");
  }
}
