"use client";

import { usePathname } from "next/navigation";
import { ThemeProvider as NextThemesProvider } from "next-themes";
import type { ReactNode } from "react";

/**
 * Pages that are always dark, whatever theme the visitor chose: the home
 * page is a dark film and its sections are designed on that ground. The
 * chosen theme still applies everywhere else.
 */
const ALWAYS_DARK = new Set(["/"]);

export function ThemeProvider({
  children,
}: {
  children: ReactNode;
}) {
  const pathname = usePathname();

  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme="dark"
      enableSystem
      disableTransitionOnChange
      forcedTheme={ALWAYS_DARK.has(pathname) ? "dark" : undefined}
    >
      {children}
    </NextThemesProvider>
  );
}
