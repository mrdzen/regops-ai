// shadcn/ui Badge (copied in, with this app's tones).
import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva("inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium", {
  variants: {
    tone: {
      neutral: "border-slate-300 bg-white text-slate-700",
      positive: "border-emerald-300 bg-emerald-50 text-emerald-800",
      caution: "border-amber-300 bg-amber-50 text-amber-900",
      negative: "border-red-300 bg-red-50 text-red-800",
      info: "border-sky-300 bg-sky-50 text-sky-800",
      dark: "border-slate-800 bg-slate-800 text-white",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
