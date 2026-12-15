import { Platform } from "react-native";
import type { ClubNews } from "@tyb/schema";
import { shareLinks } from "../../lib/app-links";

/** Share-sheet content for a post, linking to its public page (which opens
 *  the app when installed). iOS shows `url` as a rich link; Android ignores
 *  it, so the link goes in the message there. */
export function newsShareContent(item: ClubNews, text: string): { title: string; message: string; url?: string } {
  const url = shareLinks.news(String(item.id));
  return Platform.OS === "ios" ? { title: item.title, message: text, url } : { title: item.title, message: `${text}\n\n${url}` };
}
