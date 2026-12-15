import { useEffect, useRef } from "react";
import { useNavigation } from "expo-router";
import { usePreventRemove } from "expo-router/react-navigation";
import { dialog } from "@tyb/ui-native";

/**
 * Guards a scorecard with unsaved edits against being left — header back,
 * a tab press (RoleScreen tabs use router.replace), Android back or a swipe.
 * Asks "Discard unsaved scores?" with Save / Discard / Cancel; Save only
 * leaves once `save()` reports success.
 *
 * `save` may change identity every render; the latest one is always used.
 */
export function useUnsavedScoresGuard(hasUnsaved: boolean, save: () => Promise<boolean>) {
  const navigation = useNavigation();
  const saveRef = useRef(save);
  useEffect(() => {
    saveRef.current = save;
  });

  usePreventRemove(hasUnsaved, ({ data }) => {
    dialog.alert(
      "Discard unsaved scores?",
      "Some scores on this card haven't been saved yet.",
      [
        {
          text: "Save",
          onPress: () => {
            void saveRef.current().then((ok) => {
              if (ok) navigation.dispatch(data.action);
            });
          },
        },
        { text: "Discard", style: "destructive", onPress: () => navigation.dispatch(data.action) },
        { text: "Cancel", style: "cancel" },
      ],
      { tone: "warning" },
    );
  });
}
