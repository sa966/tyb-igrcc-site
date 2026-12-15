import { type ComponentPropsWithoutRef, type ElementType } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const headingVariants = cva(
  "text-balance break-words font-medium tracking-tight text-foreground",
  {
    variants: {
      size: {
        xs: "text-sm leading-tight sm:text-base",
        sm: "text-base leading-tight sm:text-lg md:text-xl",
        md: "text-lg leading-snug sm:text-xl xl:text-2xl",
        lg: "text-xl leading-snug sm:text-2xl xl:text-3xl",
      },
      tone: {
        default: "text-foreground",
        contrast: "text-foreground",
        muted: "text-muted-foreground",
        inverted: "text-white",
      },
      weight: {
        medium: "font-medium",
        semibold: "font-semibold",
        bold: "font-bold",
      },
      align: {
        left: "text-left",
        center: "text-center",
        right: "text-right",
      },
    },
    defaultVariants: {
      size: "sm",
      tone: "default",
      weight: "medium",
      align: "left",
    },
  },
);

const textVariants = cva(
  "text-balance break-words text-sm leading-relaxed text-muted-foreground",
  {
    variants: {
      size: {
        xs: "text-xs leading-normal sm:text-sm",
        sm: "text-sm leading-relaxed md:text-[15px]",
        md: "text-sm leading-relaxed sm:text-base md:text-lg",
        lg: "text-base leading-relaxed sm:text-lg md:text-xl",
      },
      tone: {
        muted: "text-muted-foreground",
        subtle: "text-muted-foreground",
        brand: "text-foreground",
        accent: "text-primary",
        contrast: "text-foreground",
        inverted: "text-white",
      },
      weight: {
        regular: "font-normal",
        medium: "font-medium",
        semibold: "font-semibold",
      },
      align: {
        left: "text-left",
        center: "text-center",
        right: "text-right",
      },
      variant: {
        default: "",
        eyebrow:
          "text-[11px] font-semibold uppercase tracking-[0.08em] text-muted-foreground",
        helper: "text-xs text-muted-foreground sm:text-sm",
      },
    },
    compoundVariants: [
      {
        variant: "eyebrow",
        size: "md",
        class: "text-[10px] sm:text-xs",
      },
      {
        variant: "eyebrow",
        size: "lg",
        class: "text-xs sm:text-sm",
      },
    ],
    defaultVariants: {
      size: "sm",
      tone: "muted",
      weight: "regular",
      align: "left",
      variant: "default",
    },
  },
);

type HeadingProps<T extends ElementType = "h2"> = {
  as?: T;
} & VariantProps<typeof headingVariants> &
  Omit<ComponentPropsWithoutRef<T>, "as">;

export function Heading<T extends ElementType = "h2">({
  as,
  size,
  tone,
  weight,
  align,
  className,
  ...props
}: HeadingProps<T>) {
  const Component = (as ?? "h2") as ElementType;

  return (
    <Component
      className={cn(headingVariants({ size, tone, weight, align }), className)}
      {...props}
    />
  );
}

type TextProps<T extends ElementType = "p"> = {
  as?: T;
} & VariantProps<typeof textVariants> &
  Omit<ComponentPropsWithoutRef<T>, "as">;

export function Text<T extends ElementType = "p">({
  as,
  size,
  tone,
  weight,
  align,
  variant,
  className,
  ...props
}: TextProps<T>) {
  const Component = (as ?? "p") as ElementType;

  return (
    <Component
      className={cn(textVariants({ size, tone, weight, align, variant }), className)}
      {...props}
    />
  );
}

export { headingVariants, textVariants };

