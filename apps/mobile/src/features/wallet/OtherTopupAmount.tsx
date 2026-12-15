import React, { useState } from "react";
import { Field } from "@tyb/ui-native";
import { TOPUP_AMOUNTS } from "../../lib/use-wallet-topup";

/** "Other amount" box under the top-up presets. Typing picks that amount;
 *  tapping a preset (or cancelling) empties the box. */
export function OtherTopupAmount({ amount, onChange }: { amount: number | null; onChange: (n: number | null) => void }) {
  const [text, setText] = useState("");
  // Keep what's being typed (even when it passes through a preset like 5000
  // on the way to 50000); empty once a preset is tapped or the panel resets.
  const shown = amount != null && String(amount) === text ? text : amount != null && !TOPUP_AMOUNTS.includes(amount) ? String(amount) : "";
  return (
    <Field
      value={shown ? `₦${shown.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}` : ""}
      onChangeText={(v) => {
        const digits = v.replace(/\D/g, "").replace(/^0+/, "").slice(0, 8); // drops ₦, commas, leading zeros
        setText(digits);
        onChange(digits ? Number(digits) : null);
      }}
      placeholder="Other amount (₦)"
      keyboardType="number-pad"
      returnKeyType="done"
      accessibilityLabel="Other amount in naira"
    />
  );
}
