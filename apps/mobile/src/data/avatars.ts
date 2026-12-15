import type { ImageSourcePropType } from "react-native";

import adeola from "../../assets/images/avatars/55510c9a-a6a3-4c12-9a4c-cfcd19a2d1db.jpg";
import ifeoma from "../../assets/images/avatars/9a713def-1488-4c8d-b7cc-d9ea88b1635e.jpg";
import tunde from "../../assets/images/avatars/ed30a5b0-7a41-4fb0-a1cf-7515a61d5c2f.jpg";
import ngozi from "../../assets/images/avatars/c94b1cec-a43f-4db4-b566-f2c70be06fed.jpg";
import bola from "../../assets/images/avatars/ec566018-e5a1-4475-9d0c-562ce4e0c302.jpg";
import kelechi from "../../assets/images/avatars/6090c23a-422e-4a88-a38e-fb30fd081294.jpg";
import marshal from "../../assets/images/avatars/743d9e45-8792-4042-afea-47659fab8044.jpg";
import starter from "../../assets/images/avatars/f5f2a7d8-ee47-4244-9317-044ed57626a5.jpg";
import heroImage from "../../assets/images/avatars/26aa641e-ccaa-4ae3-9138-632142a786c6.jpg";

export type AvatarSource = ImageSourcePropType;

export const avatars: Record<string, AvatarSource> = {
  adeola,
  ifeoma,
  tunde,
  ngozi,
  bola,
  kelechi,
  marshal,
  starter,
};

export { heroImage };
