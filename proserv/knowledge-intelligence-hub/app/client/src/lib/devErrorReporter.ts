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
 * Vite's HMR client opens a dev WebSocket for live reload. Behind a proxy that
 * doesn't forward it (Databricks Apps / the preview proxy), the socket closes
 * before opening and Vite throws "WebSocket closed without opened." It's
 * harmless (no live-reload here), so we don't forward it as a client error.
 */
function isViteHmrNoise(msg: string): boolean {
  return msg.includes('WebSocket closed without opened') || msg.includes('[vite]');
}

export function reportClientError(
  err: unknown,
  source: ClientErrorPayload['source'],
): void {
  if (!import.meta.env.DEV) return;
  const e = err as { message?: string; stack?: string } | undefined;
  const message = e?.message ?? String(err ?? 'unknown');
  if (isViteHmrNoise(message)) return;
  const payload: ClientErrorPayload = {
    message,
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
