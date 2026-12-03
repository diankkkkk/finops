import { ThemeProvider } from "@/components/apx/theme-provider";
import { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet } from "@tanstack/react-router";
import { Toaster } from "sonner";
import { AppModeProvider } from "@/lib/app-mode-context";

export const Route = createRootRouteWithContext<{
  queryClient: QueryClient;
}>()({
  component: () => (
    <ThemeProvider defaultTheme="dark" storageKey="apx-ui-theme">
      <AppModeProvider>
        <Outlet />
        <Toaster richColors />
      </AppModeProvider>
    </ThemeProvider>
  ),
});
