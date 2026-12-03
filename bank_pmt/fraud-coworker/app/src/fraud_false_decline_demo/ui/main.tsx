import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// The kit's console styles from @databricks/fins-coworker-ui, imported once at the root: tokens, then components, in the
// barrel's order. The barrel (console.css) opens with a render-blocking @import of Google Fonts, so the shell imports its
// partials and loads the fonts itself (DM Sans and DM Mono, OFL-1.1, weights the screens use; font-display: swap).
import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/dm-mono/400.css";
import "@fontsource/dm-mono/500.css";
import "@databricks/fins-coworker-ui/styles/console-tokens.css";
import "@databricks/fins-coworker-ui/styles/console-components.css";
import "@/styles/globals.css";
import { routeTree } from "@/types/routeTree.gen";

import { RouterProvider, createRouter } from "@tanstack/react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { retryQuery } from "@/lib/query";

// Create a new query client instance. Only transient failures are retried (retryQuery): a 4xx or a 500 shows at once.
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: retryQuery } } });

const router = createRouter({
  routeTree,
  context: {
    queryClient,
  },
  defaultPreload: "intent",
  // Since we're using React Query, we don't want loader calls to ever be stale
  // This will ensure that the loader is always called when the route is preloaded or visited
  defaultPreloadStaleTime: 0,
  scrollRestoration: true,
});

// Register things for typesafety
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

const rootElement = document.getElementById("root")!;

if (!rootElement.innerHTML) {
  const root = createRoot(rootElement);
  root.render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>,
  );
}
