import Link from "next/link";
import {
  ArrowRight,
  Cloud,
  GitCompare,
  Layers,
  ShieldCheck,
} from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";

/**
 * Get Helix data in your cloud — subscriber-facing view of cross-cloud
 * delivery. Answers "where can I subscribe?" and "do I need a Databricks
 * account?". The publisher-side architecture story lives in the Why
 * Databricks modal (cross-cloud explainer), not here.
 */
export default function CrossCloudPage() {
  return (
      <ModulePage
        breadcrumb={[{ label: "Get Helix in your cloud" }]}
        title="Get Helix in your cloud"
        blurb="Subscribe through your cloud's marketplace. Helix is published as open-format Iceberg / Delta tables and consumed via open sharing protocols — read it from Databricks, Snowflake, BigQuery, Athena, Trino, Spark, or any Iceberg-compatible engine. No Helix SDK required."
        toolbar={<WhyDatabricks sectionId="cross-cloud" />}
      >
        {/* Marketplace cards — the primary subscriber action. */}
        <SectionCard
          title="Where to subscribe"
          action={<span className="text-[11px] text-slate-500">4 marketplaces · same dataset</span>}
        >
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
            <MarketplaceCard
              name="Databricks Marketplace"
              cloudLine="If your team is on Databricks"
              connect="Open the listing → click Get Access → land in your Unity Catalog."
              protocol="Delta Sharing"
              badge="Open"
              href="https://marketplace.databricks.com/?itm_source=www&itm_category=product&itm_page=marketplace&itm_location=body&itm_component=hero"
            />
            <MarketplaceCard
              name="Snowflake Marketplace"
              cloudLine="If your team is on Snowflake"
              connect="Add the listing to your Snowflake account → query via Iceberg REST as a native table."
              protocol="Iceberg REST"
            />
            <MarketplaceCard
              name="AWS Data Exchange"
              cloudLine="If your team is on AWS / Athena / Redshift"
              connect="Subscribe in the AWS console → query S3-backed Iceberg from Athena, Redshift, EMR, or Glue."
              protocol="Iceberg / S3"
            />
            <MarketplaceCard
              name="GCP Analytics Hub"
              cloudLine="If your team is on Google Cloud / BigQuery"
              connect="Accept the share in Analytics Hub → BigQuery reads the Iceberg external table directly."
              protocol="Iceberg / GCS"
            />
          </div>
        </SectionCard>

        {/* What this means for the subscriber. */}
        <div className="mt-5 grid grid-cols-1 lg:grid-cols-2 gap-5">
          <SectionCard title="What you get">
            <ul className="list-disc pl-5 space-y-2 marker:text-slate-400 text-[12.5px] text-slate-700 leading-relaxed">
              <li>
                <strong>Read from your existing engine.</strong> If your tool speaks Delta Sharing or Iceberg, it works. No <BrandedText>Helix</BrandedText> SDK to install, no new client library.
              </li>
              <li>
                <strong>Consume in your cloud.</strong> No data motion across regions. No new VPC peering. No firewall rules.
              </li>
              <li>
                <strong>Always-fresh data.</strong> Reading the share <em>is</em> reading <BrandedText>Helix</BrandedText>&apos;s table. No batch refresh job to monitor; no per-customer pipeline to babysit.
              </li>
              <li>
                <strong>One semantic model everywhere.</strong> The ontology (FIBO / GICS / ISO mappings) flows with the share so your ETL aligns automatically — same column meaning whether you read it from Databricks, Snowflake, or Athena.
              </li>
            </ul>
          </SectionCard>

          <SectionCard title="Two open protocols, your pick">
            <div className="grid grid-cols-1 gap-3 text-[12.5px]">
              <div className="border border-slate-200 rounded-md p-3.5 bg-white">
                <div className="flex items-center gap-2 mb-1">
                  <Layers className="h-3.5 w-3.5 text-emerald-600" />
                  <span className="font-semibold text-slate-900">Delta Sharing</span>
                  <span className="text-[10.5px] font-medium px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">Open standard</span>
                </div>
                <p className="text-slate-600 leading-snug">
                  REST-based share-protocol. Native in Databricks. Clients exist for Spark, Trino, DuckDB, Pandas, Power BI. Works from any cloud or on-prem — just an HTTPS endpoint plus a token.
                </p>
              </div>
              <div className="border border-slate-200 rounded-md p-3.5 bg-white">
                <div className="flex items-center gap-2 mb-1">
                  <Layers className="h-3.5 w-3.5 text-blue-600" />
                  <span className="font-semibold text-slate-900">Iceberg REST Catalog</span>
                  <span className="text-[10.5px] font-medium px-1.5 py-0.5 rounded bg-blue-50 text-[color:var(--brand-topbar)] border border-blue-200">Open standard</span>
                </div>
                <p className="text-slate-600 leading-snug">
                  Catalog API every Iceberg-compatible engine speaks — Snowflake, BigQuery (via external table), Athena, Trino, Spark, Flink, Dremio. The underlying Parquet files are the same ones Databricks reads via Delta.
                </p>
              </div>
            </div>
          </SectionCard>
        </div>

        {/* Subscriber-facing FAQ. */}
        <div className="mt-5">
          <SectionCard title="Common questions">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-4">
              <FaqRow
                icon={Cloud}
                q="I'm on Snowflake. Do I need a Databricks account?"
                a="No. The Snowflake Marketplace listing reads the dataset via Iceberg REST — Helix's published files appear as native Iceberg tables in your Snowflake catalog."
              />
              <FaqRow
                icon={GitCompare}
                q="Can I use my existing tools / readers?"
                a="Yes. Any tool that speaks Delta Sharing or Iceberg (Spark, Trino, DuckDB, Pandas, Power BI, Athena, BigQuery, etc.) connects directly. No Helix-specific SDK."
              />
              <FaqRow
                icon={ShieldCheck}
                q="What about governance and audit on my side?"
                a="Your reads inherit your catalog's governance (UC if you're on Databricks, Snowflake's RBAC, etc.). On the Helix side, every read is captured in the audit log on your My Activity page."
              />
              <FaqRow
                icon={Cloud}
                q="We're on-prem or in a non-major cloud. Still possible?"
                a="Yes. Delta Sharing is HTTPS + a token — any reader (open-source delta-sharing client, on-prem Spark, etc.) can connect from anywhere with outbound HTTPS access."
              />
            </div>
          </SectionCard>
        </div>

        {/* Where to go next. */}
        <div className="mt-5 grid grid-cols-1 md:grid-cols-3 gap-3">
          <CrossLink
            href="/products"
            title="Browse the catalog"
            body="Pick a data product or model — every listing is shareable to all 4 marketplaces."
          />
          <CrossLink
            href="/bundle-builder"
            title="Build a custom bundle"
            body="Combine products into a tailored share. Reaches every marketplace via the same open protocols."
          />
          <CrossLink
            href="/ontology"
            title="See the semantic layer"
            body="FIBO / GICS / ISO mappings travel with the share — your ETL aligns without weeks of hand mapping."
          />
        </div>
      </ModulePage>
  );
}

/* ── Helpers ─────────────────────────────────────────────────────────── */

function MarketplaceCard({
  name,
  cloudLine,
  connect,
  protocol,
  badge,
  href,
}: {
  name: string;
  cloudLine: string;
  connect: string;
  protocol: string;
  badge?: string;
  href?: string;
}) {
  const inner = (
    <div className="border border-slate-200 rounded-md p-4 bg-white hover:border-slate-400 hover:shadow-sm transition h-full flex flex-col">
      <div className="flex items-start justify-between gap-2 mb-1.5">
        <div className="text-[13px] font-semibold text-slate-900 leading-snug">{name}</div>
        {badge && (
          <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 shrink-0">
            {badge}
          </span>
        )}
      </div>
      <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1.5">
        {cloudLine}
      </div>
      <p className="text-[11.5px] text-slate-600 leading-snug flex-1">
        <BrandedText>{connect}</BrandedText>
      </p>
      <div className="mt-2 inline-flex items-center gap-1 text-[10.5px] font-mono text-slate-700 self-start px-1.5 py-0.5 rounded bg-slate-100">
        <Layers className="h-2.5 w-2.5 text-slate-500" />
        {protocol}
      </div>
    </div>
  );
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {inner}
    </a>
  ) : (
    inner
  );
}

function FaqRow({
  icon: Icon,
  q,
  a,
}: {
  icon: typeof Cloud;
  q: string;
  a: string;
}) {
  return (
    <div className="flex items-start gap-2.5">
      <Icon className="h-4 w-4 text-slate-400 mt-0.5 shrink-0" />
      <div className="min-w-0">
        <div className="text-[12.5px] font-semibold text-slate-900 mb-0.5">{q}</div>
        <p className="text-[12px] text-slate-600 leading-relaxed">
          <BrandedText>{a}</BrandedText>
        </p>
      </div>
    </div>
  );
}

function CrossLink({
  href,
  title,
  body,
}: {
  href: string;
  title: string;
  body: string;
}) {
  return (
    <Link
      href={href}
      className="group border border-slate-200 rounded-md p-4 bg-white hover:border-[color:var(--brand-topbar)] hover:shadow-sm transition flex flex-col"
    >
      <div className="flex items-center justify-between mb-1">
        <div className="text-[13px] font-semibold text-slate-900">{title}</div>
        <ArrowRight className="h-3.5 w-3.5 text-slate-400 group-hover:text-[color:var(--brand-topbar)] group-hover:translate-x-0.5 transition" />
      </div>
      <p className="text-[11.5px] text-slate-600 leading-snug">
        <BrandedText>{body}</BrandedText>
      </p>
    </Link>
  );
}
