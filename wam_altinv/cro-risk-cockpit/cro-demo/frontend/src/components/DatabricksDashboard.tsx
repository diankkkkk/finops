import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";

const WORKSPACE_HOST = "https://fevm-serverless-stable-suresh.cloud.databricks.com";

interface Props {
  dashboardId: string;
  title: string;
  description?: string;
}

export default function DatabricksDashboard({ dashboardId, title, description }: Props) {
  const [embedUrl, setEmbedUrl] = useState<string>("");

  useEffect(() => {
    const base = `${WORKSPACE_HOST}/embed/dashboardsv3/${dashboardId}`;
    fetch("/api/embed-token")
      .then((r) => r.json())
      .then((d) => {
        setEmbedUrl(d.token ? `${base}?token=${encodeURIComponent(d.token)}` : base);
      })
      .catch(() => setEmbedUrl(base));
  }, [dashboardId]);

  const workspaceUrl = `${WORKSPACE_HOST}/sql/dashboardsv3/${dashboardId}`;

  return (
    <div className="flex flex-col gap-2" style={{ height: "calc(100vh - 136px)" }}>
      {/* Slim header */}
      <div className="flex items-center justify-between flex-shrink-0">
        <div>
          <h1 className="text-[14px] font-semibold text-white">{title}</h1>
          {description && (
            <p className="text-[11px] text-slate-400 mt-0.5">{description}</p>
          )}
        </div>
        <a
          href={workspaceUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-1.5 px-3 py-1.5 text-[11px] font-medium text-white bg-brand-primary hover:bg-blue-700 rounded transition-colors flex-shrink-0"
        >
          <ExternalLink className="w-3 h-3" />
          Open in Databricks
        </a>
      </div>

      {/* Full-height iframe — only rendered once token is ready */}
      {embedUrl && (
        <iframe
          key={embedUrl}
          src={embedUrl}
          title={title}
          className="flex-1 w-full rounded-lg border border-[#1E3A5F] bg-[#0B1220]"
          style={{ minHeight: 0 }}
          allow="fullscreen"
        />
      )}
    </div>
  );
}
