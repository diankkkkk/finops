import { useEffect, useState } from 'react';
import { useTheme } from 'next-themes';
import { Card, CardContent, CardHeader, CardTitle } from '@databricks/appkit-ui/react';
import { Moon, Sun, ShieldCheck, Database } from 'lucide-react';
import { useAdvisor } from '../../contexts/AdvisorContext';
import { navForRole, ROLE_LABEL } from '../../roles';

export function SettingsPage() {
  const { resolvedTheme, setTheme } = useTheme();
  const { advisors, advisor, setAdvisorId, loading } = useAdvisor();
  const [mounted, setMounted] = useState(false);
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setMounted(true), []);
  const isDark = resolvedTheme === 'dark';

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Settings</h2>
        <p className="text-sm text-muted-foreground mt-0.5">Theme, advisor context, and governance controls.</p>
      </div>

      <Card className="shadow-sm">
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-center justify-between">
            <span className="text-sm text-foreground">Color theme</span>
            <button
              onClick={() => setTheme(isDark ? 'light' : 'dark')}
              className="flex items-center gap-2 text-sm rounded-lg border border-border px-3 py-1.5 text-foreground hover:bg-muted transition-colors"
            >
              {mounted && (isDark ? <Sun size={15} strokeWidth={1.75} /> : <Moon size={15} strokeWidth={1.75} />)}
              {mounted ? (isDark ? 'Dark mode' : 'Light mode') : 'Theme'}
            </button>
          </div>
        </CardContent>
      </Card>

      <Card className="shadow-sm">
        <CardHeader>
          <CardTitle>Persona &amp; access</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center justify-between gap-4">
            <div className="min-w-0">
              <p className="text-sm text-foreground truncate">{advisor.name}</p>
              <p className="text-xs text-muted-foreground truncate">
                {advisor.title} · {ROLE_LABEL[advisor.role]}
              </p>
            </div>
            <select
              value={advisor.advisorId}
              onChange={(e) => setAdvisorId(e.target.value)}
              disabled={loading}
              className="text-sm rounded-lg border border-border bg-background px-3 py-1.5 text-foreground focus:outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
            >
              {advisors.map((a) => (
                <option key={a.advisorId} value={a.advisorId}>
                  {a.name} — {ROLE_LABEL[a.role]}
                </option>
              ))}
            </select>
          </div>
          <div className="text-xs text-muted-foreground">
            <span className="text-foreground font-medium">Visible sections: </span>
            {navForRole(advisor.role)
              .map((n) => n.label)
              .join(' · ')}
          </div>
        </CardContent>
      </Card>

      <Card className="shadow-sm">
        <CardHeader>
          <CardTitle>Governance & Responsible AI</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-full bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
              <ShieldCheck size={18} strokeWidth={1.75} />
            </div>
            <div className="text-sm text-muted-foreground leading-relaxed">
              All insights are grounded in governed data managed in Unity Catalog. Agent outputs cite their structured
              and unstructured sources, and restricted households render masked fields under elevated-confidentiality
              controls. Advisor and trust-officer review is required before any client-facing recommendation is sent.
            </div>
          </div>
        </CardContent>
      </Card>

      <Card className="shadow-sm">
        <CardHeader>
          <CardTitle>Data & Sources</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-start gap-3">
            <div className="w-9 h-9 rounded-full bg-primary/10 flex items-center justify-center text-primary flex-shrink-0">
              <Database size={18} strokeWidth={1.75} />
            </div>
            <div className="text-sm text-muted-foreground leading-relaxed">
              Every screen reads governed structured and unstructured data from Unity Catalog. Trust and estate
              documents are ingested via Lakeflow Connect and indexed for retrieval; portfolio, relationship, and
              activity metrics are served from curated <code className="text-xs">gold_app_*</code> tables. All figures
              trace back to a single reconciled source per household.
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
