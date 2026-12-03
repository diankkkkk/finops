import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet } from "@tanstack/react-router";
import { Toaster } from "sonner";
import { ThemeProvider } from "@/components/apx/theme-provider";
import { PersonaProvider } from "@/components/apx/persona-provider";

export const Route = createRootRouteWithContext<{
  queryClient: QueryClient;
}>()({
  component: () => (
    <ThemeProvider defaultTheme="dark" storageKey="td-ui-theme">
      <PersonaProvider storageKey="td-persona">
        <Outlet />
        <Toaster richColors />
      </PersonaProvider>
    </ThemeProvider>
  ),
});
