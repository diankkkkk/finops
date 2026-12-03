/**
 * Dev-only: forward browser errors to the server terminal so they show up
 * alongside backend logs. Compiled out in prod builds via `import.meta.env.DEV`.
 *
 * Matching backend endpoint is registered only when DEV_CLIENT_ERROR_LOG=1
 * (see start.sh + server/routes/dev-log.ts).
 */

type ClientErrorPayload = {
  message: string;
  stack?: string;
  source: 'boundary' | 'window' | 'unhandledrejection';
  url: string;
};

/**
 * Infra noise we must NOT report: Vite's HMR client and the preview proxy both
 * open a dev WebSocket that routinely closes before it opens (proxy hop, tab
 * backgrounding, reconnection). It surfaces as an unhandled rejection but is
 * not an app fault — reporting it just spams the server log with CLIENT ERR.
 */
function isPreviewNoise(message: string, stack?: string): boolean {
  const hay = `${message} ${stack ?? ''}`;
  return (
    /WebSocket closed without opened/i.test(hay) ||
    /@vite\/client/i.test(hay) ||
    /vite.*ws|hmr/i.test(hay)
  );
}

export function reportClientError(
  err: unknown,
  source: ClientErrorPayload['source'],
): void {
  if (!import.meta.env.DEV) return;
  const e = err as { message?: string; stack?: string } | undefined;
  if (isPreviewNoise(e?.message ?? String(err ?? ''), e?.stack)) return;
  const payload: ClientErrorPayload = {
    message: e?.message ?? String(err ?? 'unknown'),
    stack: e?.stack,
    source,
    url: window.location.href,
  };
  const body = JSON.stringify(payload);
  try {
    if (navigator.sendBeacon) {
      navigator.sendBeacon(
        '/api/log/client-error',
        new Blob([body], { type: 'application/json' }),
      );
    } else {
      void fetch('/api/log/client-error', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body,
        keepalive: true,
      });
    }
  } catch {
    // Never let the reporter itself crash the app.
  }
}

export function installGlobalErrorHandlers(): void {
  if (!import.meta.env.DEV) return;
  window.addEventListener('error', (ev) => {
    reportClientError(ev.error ?? ev.message, 'window');
  });
  window.addEventListener('unhandledrejection', (ev) => {
    reportClientError(ev.reason, 'unhandledrejection');
  });
}
