import { Fraunces_600SemiBold, Fraunces_700Bold } from "@expo-google-fonts/fraunces";
import {
  Inter_400Regular,
  Inter_500Medium,
  Inter_600SemiBold,
  Inter_700Bold,
  Inter_800ExtraBold,
} from "@expo-google-fonts/inter";
import {
  InterTight_400Regular,
  InterTight_600SemiBold,
  InterTight_700Bold,
  InterTight_800ExtraBold,
} from "@expo-google-fonts/inter-tight";

/**
 * Font sources registered with expo-font.
 *
 * General Sans is the website's face. Convention: the family token in
 * `@tyb/tokens` is the 400 weight name; heavier weights register as
 * "<Base>-<weight>" matching `ui-native`'s Text lookup. General Sans stops at
 * Semibold, so 700 and 800 use it too. Fraunces (headlines) registers 600 as
 * its base face and 700 as "Fraunces-700".
 */
const generalSansRegular = require("../../assets/fonts/GeneralSans-Regular.ttf");
const generalSansMedium = require("../../assets/fonts/GeneralSans-Medium.ttf");
const generalSansSemibold = require("../../assets/fonts/GeneralSans-Semibold.ttf");
const generalSansLight = require("../../assets/fonts/GeneralSans-Light.ttf");

export const fontSources = {
  GeneralSans: generalSansRegular,
  "GeneralSans-300": generalSansLight,
  "GeneralSans-500": generalSansMedium,
  "GeneralSans-600": generalSansSemibold,
  "GeneralSans-700": generalSansSemibold,
  "GeneralSans-800": generalSansSemibold,
  Fraunces: Fraunces_600SemiBold,
  "Fraunces-700": Fraunces_700Bold,
  // The earlier faces: used while the `ui_revamp` flag is off.
  Inter: Inter_400Regular,
  "Inter-500": Inter_500Medium,
  "Inter-600": Inter_600SemiBold,
  "Inter-700": Inter_700Bold,
  "Inter-800": Inter_800ExtraBold,
  InterTight: InterTight_400Regular,
  "InterTight-600": InterTight_600SemiBold,
  "InterTight-700": InterTight_700Bold,
  "InterTight-800": InterTight_800ExtraBold,
} as const;
