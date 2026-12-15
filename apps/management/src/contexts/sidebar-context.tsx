"use client";

import {
  PropsWithChildren,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactElement,
} from "react";

import { DeviceType, useDeviceType } from "@/hooks/use-device-type";

type SidebarContextValue = {
  deviceType: DeviceType;
  isOpen: boolean;
  isCollapsed: boolean;
  open: () => void;
  close: () => void;
  toggle: () => void;
  collapse: () => void;
  expand: () => void;
  toggleCollapse: () => void;
};

const SidebarContext = createContext<SidebarContextValue | undefined>(undefined);

const COLLAPSED_STORAGE_KEY = "tyb-admin-sidebar-collapsed";

function readStoredCollapsed(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(COLLAPSED_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function SidebarProvider({ children }: PropsWithChildren): ReactElement {
  const deviceType = useDeviceType();
  // Desktop has its own sidebar. The mobile drawer starts closed on every load.
  const [isOpen, setIsOpen] = useState(false);
  // Open by default on every device -- only an explicit collapse (persisted
  // below) should narrow it, not just having a desktop-width window.
  const [isCollapsed, setIsCollapsed] = useState(readStoredCollapsed);

  const prevDeviceTypeRef = useRef(deviceType);
  useEffect(() => {
    if (prevDeviceTypeRef.current !== deviceType) {
      setIsOpen(false);

      if (deviceType !== "desktop") {
        setIsCollapsed(false);
      }
      prevDeviceTypeRef.current = deviceType;
    }
  }, [deviceType]);

  const persistCollapsed = useCallback((next: boolean) => {
    setIsCollapsed(next);
    try {
      window.localStorage.setItem(COLLAPSED_STORAGE_KEY, String(next));
    } catch {
      // localStorage can throw in private browsing -- the in-memory state
      // above still works for the rest of this session.
    }
  }, []);

  const open = useCallback(() => setIsOpen(true), []);
  const close = useCallback(() => setIsOpen(false), []);
  const toggle = useCallback(() => setIsOpen((previous) => !previous), []);
  const collapse = useCallback(() => persistCollapsed(true), [persistCollapsed]);
  const expand = useCallback(() => persistCollapsed(false), [persistCollapsed]);
  const toggleCollapse = useCallback(
    () => persistCollapsed(!isCollapsed),
    [isCollapsed, persistCollapsed],
  );

  const value = useMemo(
    () => ({
      deviceType,
      isOpen,
      isCollapsed,
      open,
      close,
      toggle,
      collapse,
      expand,
      toggleCollapse,
    }),
    [deviceType, isOpen, isCollapsed, open, close, toggle, collapse, expand, toggleCollapse],
  );

  return <SidebarContext.Provider value={value}>{children}</SidebarContext.Provider>;
}

export function useSidebar(): SidebarContextValue {
  const context = useContext(SidebarContext);

  if (!context) {
    throw new Error("useSidebar must be used within a SidebarProvider");
  }

  return context;
}

