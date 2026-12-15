"use client";

import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "./dropdown-menu";
import type { ComponentPropsWithoutRef } from "react";

import { cn } from "@/lib/utils";

type DropdownContentProps = ComponentPropsWithoutRef<typeof DropdownMenuContent>;
type DropdownItemProps = ComponentPropsWithoutRef<typeof DropdownMenuItem>;
type DropdownLabelProps = ComponentPropsWithoutRef<typeof DropdownMenuLabel>;
type DropdownSeparatorProps = ComponentPropsWithoutRef<typeof DropdownMenuSeparator>;

const contentBaseClasses =
  "z-50 min-w-[10rem] max-h-[50rem] overflow-hidden rounded-lg border border-border bg-popover p-1.5 text-sm text-popover-foreground shadow-lg";

const itemBaseClasses =
  "flex cursor-pointer select-none items-start gap-2 rounded-md px-3 py-2 text-left text-sm font-medium text-foreground transition hover:bg-muted focus:bg-muted";

const labelBaseClasses = "px-3 pb-1.5 pt-2 text-xs font-semibold text-muted-foreground";

const separatorBaseClasses = "my-1.5 h-px bg-border";

export const AppDropdown = DropdownMenu;
export const AppDropdownTrigger = DropdownMenuTrigger;

export const AppDropdownContent = ({
  sideOffset = 14,
  className,
  ...props
}: DropdownContentProps) => (
  <DropdownMenuContent
    sideOffset={sideOffset}
    align="end"
    className={cn(contentBaseClasses, className)}
    {...props}
  />
);

export const AppDropdownItem = ({ className, ...props }: DropdownItemProps) => (
  <DropdownMenuItem className={cn(itemBaseClasses, className)} {...props} />
);

export const AppDropdownCheckboxItem = DropdownMenuCheckboxItem;
export const AppDropdownRadioGroup = DropdownMenuRadioGroup;
export const AppDropdownRadioItem = DropdownMenuRadioItem;

export const AppDropdownLabel = ({ className, ...props }: DropdownLabelProps) => (
  <DropdownMenuLabel className={cn(labelBaseClasses, className)} {...props} />
);

export const AppDropdownSeparator = ({ className, ...props }: DropdownSeparatorProps) => (
  <DropdownMenuSeparator className={cn(separatorBaseClasses, className)} {...props} />
);

export const AppDropdownShortcut = DropdownMenuShortcut;
export const AppDropdownSub = DropdownMenuSub;
export const AppDropdownSubTrigger = DropdownMenuSubTrigger;
export const AppDropdownSubContent = DropdownMenuSubContent;


