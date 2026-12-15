import React, { useMemo } from "react";
import Svg, { Path, Rect } from "react-native-svg";

/**
 * Draws a QR code from the module grid the API sends (`share_qr`: rows of
 * "1"/"0"), as one vector path — crisp at any size, in our own colours, with
 * no QR encoder on the device. Adds the standard 4-module quiet zone.
 */
export function QrCode({
  rows,
  size,
  color = "#123524",
  background = "#FFFFFF",
}: {
  rows: string[];
  size: number;
  color?: string;
  background?: string;
}) {
  const quiet = 4;
  const n = rows.length;
  const total = n + quiet * 2;
  const d = useMemo(() => {
    let path = "";
    rows.forEach((row, y) => {
      for (let x = 0; x < row.length; x += 1) {
        if (row[x] !== "1") continue;
        // Merge horizontal runs into one rect to keep the path short.
        let run = 1;
        while (x + run < row.length && row[x + run] === "1") run += 1;
        path += `M${x + quiet} ${y + quiet}h${run}v1h-${run}z`;
        x += run - 1;
      }
    });
    return path;
  }, [rows]);

  if (n === 0) return null;
  return (
    <Svg width={size} height={size} viewBox={`0 0 ${total} ${total}`}>
      <Rect x={0} y={0} width={total} height={total} fill={background} />
      <Path d={d} fill={color} />
    </Svg>
  );
}
