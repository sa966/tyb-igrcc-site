import React, { useEffect } from "react";
import { Redirect, type Href } from "expo-router";
import { useAuth } from "../lib/auth-context";
import { clearPendingSharedLink, peekPendingSharedLink } from "../lib/app-links";

export default function IndexRoute() {
  const { status, workspace } = useAuth();
  // Every sign-in path lands here, so a shared link opened while signed out
  // resumes now.
  const pending = status === "signedIn" ? peekPendingSharedLink() : null;
  useEffect(() => {
    if (pending) clearPendingSharedLink();
  }, [pending]);
  if (status === "loading") return null;
  if (status === "signedOut") return <Redirect href="/welcome" />;
  return <Redirect href={(pending ?? `/${workspace}`) as Href} />;
}
