import { createApp, analytics, files, genie, lakebase, server } from '@databricks/appkit';
import { trackView } from './lib/usage-tracker';
import { setupSampleLakebaseRoutes } from './routes/lakebase/todo-routes';
import { setupEscalationRoutes } from './routes/escalations';
import { setupMasChatRoute } from './routes/mas-chat';
import { setupAgentRoute } from './routes/agent';
import { setupDatasetsRoute } from './routes/datasets';

createApp({
  plugins: [
    server({ autoStart: false }),
    analytics(),
    files(),
    genie({
      // default = FI Credit Signal Explorer; altsig = the Boeing Alt-Signal Explorer
      // room embedded in the AltSig Datasets tab ("Create Genie Room" flow).
      spaces: {
        default: process.env.DATABRICKS_GENIE_SPACE_ID as string,
        altsig: process.env.DATABRICKS_GENIE_ALTSIG_SPACE_ID as string,
      },
    }),
    lakebase(),
  ],
})
  .then(async (appkit) => {
    await setupSampleLakebaseRoutes(appkit);
    await setupEscalationRoutes(appkit);
    setupMasChatRoute(appkit);
    setupAgentRoute(appkit);
    setupDatasetsRoute(appkit);
    // dbdemos-tracker: one view per page load. Only HTML GETs (not /api, not assets).
    appkit.server.extend((app) => {
      app.use((req, _res, next) => {
        if (req.method === 'GET' && !req.path.startsWith('/api') && req.headers.accept?.includes('text/html')) trackView(req, req.path);
        next();
      });
    });
    await appkit.server.start();
  })
  .catch(console.error);
