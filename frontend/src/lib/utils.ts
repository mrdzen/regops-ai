import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** The look of a text link, shared by router links and plain anchors. */
export const LINK = "text-sky-700 underline underline-offset-2";
