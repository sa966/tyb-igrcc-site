import React from "react";
import { ActivityIndicator, View } from "react-native";
import { TriangleAlert } from "lucide-react-native";
import { EmptyState } from "@tyb/ui-native";
import { semantic, spacing } from "@tyb/tokens";

/**
 * Error state for lists and sections: a short message plus a Retry action.
 * Kept visually distinct from `EmptyState` so a failed request is never read
 * as "you have nothing here".
 */
export function ErrorState({
  title = "Couldn't load this",
  message = "Check your connection and try again.",
  onRetry,
  compact = false,
}: {
  title?: string;
  message?: string | null;
  onRetry?: () => void;
  compact?: boolean;
}) {
  return (
    <EmptyState
      icon={TriangleAlert}
      iconTone="accent"
      compact={compact}
      title={title}
      hint={message ?? undefined}
      action={onRetry ? { label: "Retry", onPress: onRetry, tone: "outline" } : undefined}
    />
  );
}

/** Centered spinner for a section/list that's loading for the first time. */
export function LoadingState({ compact = false }: { compact?: boolean }) {
  return (
    <View style={{ alignItems: "center", paddingVertical: compact ? spacing.lgx : spacing.xl5 }}>
      <ActivityIndicator color={semantic.colors.brand} />
    </View>
  );
}

/**
 * Renders loading → error (with Retry) → empty → content, in that order, so
 * screens stop mapping failed fetches to empty data.
 */
export function LoadState({
  loading,
  error,
  empty,
  onRetry,
  emptyState,
  errorTitle,
  compact,
  children,
}: {
  loading: boolean;
  error: string | null | undefined;
  empty: boolean;
  onRetry?: () => void;
  emptyState: React.ReactNode;
  errorTitle?: string;
  compact?: boolean;
  children: React.ReactNode;
}) {
  if (error) return <ErrorState title={errorTitle} message={error} onRetry={onRetry} compact={compact} />;
  if (loading && empty) return <LoadingState compact={compact} />;
  if (empty) return <>{emptyState}</>;
  return <>{children}</>;
}

/** Friendly message for a failed load: the server's reason when it sent one,
 *  otherwise a generic connection hint (never axios's "status code 500"). */
export { loadErrorMessage } from "../lib/load-error";
