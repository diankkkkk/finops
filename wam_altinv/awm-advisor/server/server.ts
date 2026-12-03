import { createApp, analytics, files, genie, lakebase, server } from '@databricks/appkit';
import { trackView } from './lib/usage-tracker';
import { setupSampleLakebaseRoutes } from './routes/lakebase/todo-routes';
import { setupPortfolioChatRoute } from './routes/portfolio-chat';
import { hydrateAsync } from './cache/answerCache';
import { warmCacheAsync } from './cache/warmCache';

createApp({
  plugins: [
    server({ autoStart: false }),
    analytics(),
    files(),
    genie(),
    lakebase(),
  ],
})
  .then(async (appkit) => {
    await setupSampleLakebaseRoutes(appkit);
    setupPortfolioChatRoute(appkit);
    // dbdemos-tracker: one view per page load. Only HTML GETs (not /api, not assets).
    appkit.server.extend((app) => {
      app.use((req, _res, next) => {
        if (req.method === 'GET' && !req.path.startsWith('/api') && req.headers.accept?.includes('text/html')) trackView(req, req.path);
        next();
      });
    });
    await appkit.server.start();
    hydrateAsync(appkit);
    warmCacheAsync(appkit);
  })
  .catch(console.error);
