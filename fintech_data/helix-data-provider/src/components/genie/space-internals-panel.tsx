"use client";

/**
 * Read-only view of a Genie space's curated content (parsed from the
 * Conversation API's `serialized_space` blob).
 *
 * IA mirrors the native Databricks Genie space editor so demos can flip
 * between this publisher-side custom UI and the workspace-native view:
 *
 *   About   · description + sample questions + space metadata
 *   Data    · flat list of attached tables + metric views (with Type col)
 *   Instructions
 *      Text          · text_instructions (publisher's NL rulebook)
 *      Joins         · join_specs (declared joins with cardinality)
 *      SQL Exprs     · sql_snippets (filters / expressions / measures)
 *      SQL Queries   · example_question_sqls (certified Q→SQL pairs)
 *
 * Header has a "View in Databricks" link that opens the same space in the
 * workspace-native Genie editor, so the parity is provable in a demo.
 */

import { useQuery } from "@tanstack/react-query";
import {
  Loader2,
  Database,
  Table as TableIcon,
  GitBranch,
  ShieldCheck,
  MessageSquare,
  ExternalLink,
  Sigma,
  FunctionSquare,
  ChevronRight,
} from "lucide-react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { format as formatSql } from "sql-formatter";
import type {
  SerializedSpace,
  SerializedSpaceTable,
  SerializedSpaceTextInstruction,
  SerializedSpaceExampleQuerySql,
  SerializedSpaceJoinSpec,
  SerializedSpaceSnippet,
} from "@/lib/databricks-genie";

/** Format Databricks/Spark SQL for the curation panels. Falls back to the
 *  raw text on parse failure so the block always renders something. */
function prettifySql(sql: string): string {
  try {
    return formatSql(sql, {
      language: "spark",
      keywordCase: "upper",
      tabWidth: 2,
      linesBetweenQueries: 1,
    });
  } catch {
    return sql;
  }
}

type SpaceResponse = {
  space_id: string;
  title?: string;
  description?: string;
  warehouse_id?: string;
  serialized: SerializedSpace | null;
};

interface SpaceInternalsPanelProps {
  spaceId: string;
  /** Fired when a user clicks a sample question — the page hands this off to
   *  the chat panel's ask() handle so the question runs immediately. */
  onSampleQuestionClick?: (question: string) => void;
}

export function SpaceInternalsPanel({ spaceId, onSampleQuestionClick }: SpaceInternalsPanelProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["genie-space", spaceId],
    queryFn: async () => {
      const res = await fetch(`/api/genie/spaces/${encodeURIComponent(spaceId)}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body?.error || `Failed to load space (${res.status})`);
      }
      return (await res.json()) as SpaceResponse;
    },
    refetchOnWindowFocus: false,
    staleTime: 60_000,
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 px-4 py-6 text-[12.5px] text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading space internals…
      </div>
    );
  }

  if (error) {
    return <DatabricksErrorPanel error={error} />;
  }

  const space = data!;
  const s = space.serialized;

  const dbxHost = process.env.NEXT_PUBLIC_DATABRICKS_HOST ?? "";
  const genieUrl = dbxHost
    ? `${dbxHost.replace(/\/$/, "")}/genie/rooms/${encodeURIComponent(space.space_id)}`
    : null;

  if (!s) {
    return (
      <div className="h-full flex flex-col bg-white">
        <Header space={space} genieUrl={genieUrl} />
        <div className="px-4 py-6 text-[12.5px] text-slate-500 italic">
          Space loaded but no `serialized_space` returned. The principal needs
          CAN_EDIT on the Genie space to read its curation metadata.
        </div>
      </div>
    );
  }

  const sampleQuestions = s.config?.sample_questions ?? [];
  const tables = s.data_sources?.tables ?? [];
  const metricViews = s.data_sources?.metric_views ?? [];
  const textInstructions = s.instructions?.text_instructions ?? [];
  const exampleQs = s.instructions?.example_question_sqls ?? [];
  const sqlFunctions = s.instructions?.sql_functions ?? [];
  const joins = s.instructions?.join_specs ?? [];
  const filters = s.instructions?.sql_snippets?.filters ?? [];
  const expressions = s.instructions?.sql_snippets?.expressions ?? [];
  const measures = s.instructions?.sql_snippets?.measures ?? [];
  const benchmarks = s.benchmarks?.questions ?? [];

  // Combine tables + metric views into one typed list (matches native UI).
  // Detect Type by identifier — Genie packs both tables and metric views
  // into `data_sources.tables[]` in practice (the separate `metric_views[]`
  // array is empty in the responses we see), so the array bucket alone
  // doesn't tell us which is which. Anything in the `.metrics.` schema
  // is a Metric View; everything else is a Table.
  const kindFor = (identifier: string): "Table" | "Metric View" =>
    /\.metrics\./i.test(identifier) ? "Metric View" : "Table";
  const dataItems: Array<{ kind: "Table" | "Metric View"; row: SerializedSpaceTable }> = [
    ...tables.map((t) => ({ kind: kindFor(t.identifier), row: t })),
    // metric_views[] is empty in current responses but kept as a fallback
    // in case Genie starts separating them properly.
    ...metricViews.map((m) => ({ kind: "Metric View" as const, row: m })),
  ];

  const snippetTotal = filters.length + expressions.length + measures.length;

  return (
    <div className="h-full flex flex-col bg-white min-h-0">
      <Header space={space} genieUrl={genieUrl} />

      <Tabs defaultValue="about" className="flex-1 min-h-0 gap-0">
        <div className="px-4 pt-2 border-b border-slate-200 bg-white">
          <TabsList className="bg-transparent h-8 p-0 gap-1">
            <TopTab value="about" label="About" />
            <TopTab value="data" label="Data" count={dataItems.length} />
            <TopTab value="instructions" label="Instructions" />
          </TabsList>
        </div>

        <div className="flex-1 min-h-0 overflow-auto">
          {/* ── About ─────────────────────────────────────────────── */}
          <TabsContent value="about" className="mt-0 px-4 py-3 space-y-4">
            {space.description ? (
              <div>
                <SectionLabel title="Description" />
                <p className="text-[12.5px] text-slate-700 whitespace-pre-wrap">{space.description}</p>
              </div>
            ) : null}

            <div>
              <SectionLabel
                title="Sample questions"
                icon={<MessageSquare className="h-3.5 w-3.5 text-slate-400" />}
                subtitle="Starter prompts shown to users entering the space."
              />
              {sampleQuestions.length > 0 ? (
                <ul className="space-y-1">
                  {sampleQuestions.map((q) => {
                    const text = q.question.join(" ");
                    const clickable = !!onSampleQuestionClick;
                    return (
                      <li key={q.id}>
                        <button
                          type="button"
                          disabled={!clickable}
                          onClick={() => onSampleQuestionClick?.(text)}
                          className={`w-full text-left px-3 py-1.5 border border-slate-100 rounded-md text-[12.5px] text-slate-700 bg-slate-50 ${
                            clickable
                              ? "hover:bg-white hover:border-[color:var(--brand-topbar)] hover:text-[color:var(--brand-topbar)] cursor-pointer transition-colors"
                              : "cursor-default"
                          }`}
                          title={clickable ? "Ask Genie this question" : undefined}
                        >
                          {text}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <EmptyState>No sample questions configured.</EmptyState>
              )}
            </div>

            {benchmarks.length > 0 ? (
              <div>
                <SectionLabel
                  icon={<ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />}
                  title="Benchmarks"
                  subtitle="Curator-maintained Q/A pairs used to validate the space against regressions."
                />
                <ul className="space-y-2 text-[12px] text-slate-700">
                  {benchmarks.map((b) => (
                    <li key={b.id} className="px-2 py-1.5 border border-slate-100 rounded-md">
                      <div className="font-medium">{b.question.join(" ")}</div>
                      {b.answer?.[0]?.content?.length ? (
                        <pre className="mt-1 px-2 py-1 bg-slate-50 rounded font-mono text-[10.5px] text-slate-600 whitespace-pre overflow-x-auto leading-relaxed">
                          {b.answer[0]?.format === "SQL"
                            ? prettifySql(b.answer[0].content.join("\n"))
                            : b.answer[0].content.join("\n")}
                        </pre>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </TabsContent>

          {/* ── Data ──────────────────────────────────────────────── */}
          <TabsContent value="data" className="mt-0 px-4 py-3">
            <SectionLabel
              title="Linked data"
              subtitle="Tables + metric views attached to this space. Metric views are queried with MEASURE() and resolve to governed, pre-aggregated metrics."
            />
            {dataItems.length > 0 ? (
              <DataItemTable items={dataItems} />
            ) : (
              <EmptyState>No tables or metric views attached.</EmptyState>
            )}
          </TabsContent>

          {/* ── Instructions (with sub-tabs) ──────────────────────── */}
          <TabsContent value="instructions" className="mt-0 flex flex-col h-full min-h-0">
            <Tabs defaultValue="text" className="flex-1 min-h-0 gap-0">
              <div className="px-4 pt-2 pb-1 border-b border-slate-100 bg-slate-50/60">
                <TabsList className="bg-transparent h-7 p-0 gap-1">
                  <SubTab value="text" label="Text" count={textInstructions.length} />
                  <SubTab value="joins" label="Joins" count={joins.length} />
                  <SubTab value="sql-exprs" label="SQL Expressions" count={snippetTotal} />
                  <SubTab value="sql-queries" label="SQL Queries" count={exampleQs.length} />
                  {sqlFunctions.length > 0 ? (
                    <SubTab value="functions" label="Functions" count={sqlFunctions.length} />
                  ) : null}
                </TabsList>
              </div>

              <div className="flex-1 min-h-0 overflow-auto">
                <TabsContent value="text" className="mt-0 px-4 py-3">
                  <SectionLabel
                    icon={<MessageSquare className="h-3.5 w-3.5 text-amber-600" />}
                    title="Text instructions"
                    subtitle="Natural-language rulebook the publisher hand-wrote to steer Genie's behavior."
                  />
                  {textInstructions.length > 0 ? (
                    <TextInstructionList items={textInstructions} />
                  ) : (
                    <EmptyState>No text instructions configured.</EmptyState>
                  )}
                </TabsContent>

                <TabsContent value="joins" className="mt-0 px-4 py-3">
                  <SectionLabel
                    icon={<GitBranch className="h-3.5 w-3.5 text-slate-500" />}
                    title="Declared joins"
                    subtitle="Publisher-declared relationships with cardinality. Genie uses these instead of guessing keys."
                  />
                  {joins.length > 0 ? (
                    <JoinList items={joins} />
                  ) : (
                    <EmptyState>No joins declared.</EmptyState>
                  )}
                </TabsContent>

                <TabsContent value="sql-exprs" className="mt-0 px-4 py-3 space-y-4">
                  <SectionLabel
                    icon={<Sigma className="h-3.5 w-3.5 text-slate-500" />}
                    title="SQL expressions"
                    subtitle="Reusable filters, expressions, and measures the publisher names and Genie composes into queries."
                  />
                  {filters.length > 0 ? (
                    <SnippetGroup heading="Filters" items={filters} />
                  ) : null}
                  {expressions.length > 0 ? (
                    <SnippetGroup heading="Expressions" items={expressions} />
                  ) : null}
                  {measures.length > 0 ? (
                    <SnippetGroup heading="Measures" items={measures} />
                  ) : null}
                  {snippetTotal === 0 ? <EmptyState>No SQL expressions configured.</EmptyState> : null}
                </TabsContent>

                <TabsContent value="sql-queries" className="mt-0 px-4 py-3">
                  <SectionLabel
                    icon={<ShieldCheck className="h-3.5 w-3.5 text-[color:var(--brand-topbar)]" />}
                    title="Certified SQL queries"
                    subtitle="When Genie matches one of these example questions, it uses the publisher's SQL verbatim — no freelance generation."
                  />
                  {exampleQs.length > 0 ? (
                    <ExampleQuerySqlList items={exampleQs} />
                  ) : (
                    <EmptyState>No certified queries configured.</EmptyState>
                  )}
                </TabsContent>

                <TabsContent value="functions" className="mt-0 px-4 py-3">
                  <SectionLabel
                    icon={<FunctionSquare className="h-3.5 w-3.5 text-slate-500" />}
                    title="UC SQL functions"
                    subtitle="UC functions registered to the space — agents can invoke these as tools."
                  />
                  <ul className="space-y-0.5">
                    {sqlFunctions.map((f) => (
                      <li
                        key={f.id}
                        className="font-mono text-[11.5px] text-slate-700 px-2 py-0.5"
                      >
                        {f.identifier}
                      </li>
                    ))}
                  </ul>
                </TabsContent>
              </div>
            </Tabs>
          </TabsContent>
        </div>
      </Tabs>
    </div>
  );
}

/* ── header ──────────────────────────────────────────────────────── */

function Header({
  space,
  genieUrl,
}: {
  space: SpaceResponse;
  genieUrl: string | null;
}) {
  return (
    <div className="px-4 py-3 border-b border-slate-200 bg-white">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-[10.5px] uppercase tracking-wide text-slate-400 font-medium">
            Genie space
          </div>
          <div className="text-[14px] font-semibold text-slate-900 truncate">
            {space.title || "(untitled)"}
          </div>
        </div>
        {genieUrl ? (
          <a
            href={genieUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="shrink-0 inline-flex items-center gap-1 px-2 py-1 text-[11px] text-[color:var(--brand-topbar)] hover:bg-blue-50 rounded-md font-medium"
            title="Open this Genie space in the Databricks workspace"
          >
            View in Databricks
            <ExternalLink className="h-3 w-3" />
          </a>
        ) : null}
      </div>
    </div>
  );
}

/* ── tab triggers ─────────────────────────────────────────────────── */

function TopTab({ value, label, count }: { value: string; label: string; count?: number }) {
  return (
    <TabsTrigger
      value={value}
      className="group px-2 h-7 text-[12.5px] font-medium border-b-2 border-transparent rounded-none bg-transparent data-[state=active]:bg-transparent data-[state=active]:shadow-none data-[state=active]:border-[color:var(--brand-topbar)] data-[state=active]:text-[color:var(--brand-topbar)] text-slate-600 hover:text-slate-900"
    >
      {label}
      {typeof count === "number" ? <CountBadge n={count} /> : null}
    </TabsTrigger>
  );
}

function SubTab({ value, label, count }: { value: string; label: string; count?: number }) {
  return (
    <TabsTrigger
      value={value}
      className="group px-2 h-6 text-[11.5px] font-medium border border-transparent rounded-md bg-transparent data-[state=active]:bg-white data-[state=active]:border-slate-200 data-[state=active]:text-[color:var(--brand-topbar)] text-slate-600 hover:text-slate-900"
    >
      {label}
      {typeof count === "number" ? <CountBadge n={count} /> : null}
    </TabsTrigger>
  );
}

/** Small pill-style count for tab triggers. Slate by default; brand-tinted
 *  when the parent tab is the active one (uses Radix's data-state="active"
 *  set on the TabsTrigger, surfaced to children via the `group` className). */
function CountBadge({ n }: { n: number }) {
  return (
    <span className="ml-1.5 inline-flex items-center justify-center h-4 min-w-4 px-1 rounded-full text-[10px] font-semibold leading-none bg-slate-200 text-slate-600 group-data-[state=active]:bg-[color:var(--brand-topbar)]/15 group-data-[state=active]:text-[color:var(--brand-topbar)]">
      {n}
    </span>
  );
}

/* ── shared layout helpers ────────────────────────────────────────── */

function SectionLabel({
  icon,
  title,
  count,
  subtitle,
}: {
  icon?: React.ReactNode;
  title: string;
  count?: number;
  subtitle?: string;
}) {
  return (
    <div className="mb-2">
      <div className="flex items-baseline gap-2">
        {icon ? <span className="shrink-0 self-center">{icon}</span> : null}
        <h3 className="text-[11.5px] font-semibold uppercase tracking-wide text-slate-600">
          {title}
        </h3>
        {typeof count === "number" ? (
          <span className="text-[10.5px] text-slate-400 font-mono">· {count}</span>
        ) : null}
      </div>
      {subtitle ? <p className="mt-0.5 text-[11.5px] text-slate-500">{subtitle}</p> : null}
    </div>
  );
}

function EmptyState({ children }: { children: React.ReactNode }) {
  return (
    <div className="px-3 py-2 text-[12px] text-slate-400 italic">{children}</div>
  );
}

/* ── Data tab: flat table matching the native UI ──────────────────── */

function DataItemTable({
  items,
}: {
  items: Array<{ kind: "Table" | "Metric View"; row: SerializedSpaceTable }>;
}) {
  return (
    <div className="border border-slate-200 rounded-md overflow-hidden">
      <table className="w-full text-[12px]">
        <thead className="bg-slate-50 border-b border-slate-200">
          <tr className="text-left text-[10.5px] uppercase tracking-wide text-slate-500 font-semibold">
            <th className="px-3 py-1.5 w-8"></th>
            <th className="px-3 py-1.5">Name</th>
            <th className="px-3 py-1.5 w-32">Type</th>
            {/* "Columns" column was dropped — `column_configs` counts only
                the publisher's per-column curation overrides (descriptions,
                synonyms, exclusions), not the table's actual schema width.
                It was uniformly 0 across the demo's spaces and misled
                readers into thinking the tables were empty. */}
          </tr>
        </thead>
        <tbody>
          {items.map(({ kind, row }) => {
            const [, , leaf] = row.identifier.split(".");
            const isMv = kind === "Metric View";
            return (
              <tr key={row.identifier} className="border-t border-slate-100">
                <td className="px-3 py-2 align-top">
                  {isMv ? (
                    <Database className="h-3.5 w-3.5 text-violet-600" />
                  ) : (
                    <TableIcon className="h-3.5 w-3.5 text-emerald-600" />
                  )}
                </td>
                <td className="px-3 py-2 align-top min-w-0">
                  <div className="font-medium text-slate-800 truncate">{leaf}</div>
                  <div className="font-mono text-[10.5px] text-slate-400 truncate">
                    {row.identifier}
                  </div>
                  {row.description?.length ? (
                    <div className="mt-1 text-[11px] text-slate-500 line-clamp-2">
                      {row.description.join(" ")}
                    </div>
                  ) : null}
                </td>
                <td className="px-3 py-2 align-top text-slate-600">{kind}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/* ── Instructions sub-tab content lists ───────────────────────────── */

function TextInstructionList({ items }: { items: SerializedSpaceTextInstruction[] }) {
  return (
    <ul className="space-y-1.5">
      {items.map((t) => (
        <li
          key={t.id}
          className="px-3 py-2 border border-amber-200 bg-amber-50/50 rounded-md text-[12px] text-slate-700 whitespace-pre-wrap"
        >
          {/* Genie stores instructions as an array where elements already
              carry their own newlines (e.g. ["para1", "\n", "para2\n"]) —
              joining with "\n" double-spaced everything. Empty join. */}
          {t.content.join("")}
        </li>
      ))}
    </ul>
  );
}

function ExampleQuerySqlList({ items }: { items: SerializedSpaceExampleQuerySql[] }) {
  // Accordion: question is always visible; SQL + guidance + parameters
  // collapse behind a per-row expander so the list scans like a question
  // catalog. Uses native <details> so multiple rows can be open at once
  // (matches the SQL expander pattern in the chat panel).
  return (
    <ul className="space-y-1">
      {items.map((q) => (
        <li key={q.id}>
          <details className="group border border-slate-100 rounded-md overflow-hidden bg-white">
            <summary className="flex items-start gap-2 px-2 py-1.5 cursor-pointer hover:bg-slate-50 select-none">
              <ChevronRight className="h-3.5 w-3.5 mt-0.5 shrink-0 text-slate-400 transition-transform group-open:rotate-90" />
              <div className="min-w-0 flex-1">
                <div className="text-[12px] font-medium text-slate-800">
                  {q.question.join(" ")}
                </div>
                {q.parameters?.length || q.usage_guidance?.length ? (
                  <div className="mt-0.5 flex items-center gap-2 text-[10px] uppercase tracking-wide text-slate-400">
                    {q.parameters?.length ? (
                      <span>
                        {q.parameters.length} param{q.parameters.length === 1 ? "" : "s"}
                      </span>
                    ) : null}
                    {q.usage_guidance?.length ? <span>· guidance</span> : null}
                  </div>
                ) : null}
              </div>
            </summary>
            <div className="px-2 pb-2 pt-1 border-t border-slate-100 bg-slate-50/40">
              <pre className="px-2 py-1.5 bg-white border border-slate-200 rounded font-mono text-[10.5px] text-slate-700 whitespace-pre overflow-x-auto leading-relaxed">
                {prettifySql(q.sql.join("\n"))}
              </pre>
              {q.usage_guidance?.length ? (
                <div className="mt-1.5 text-[11px] text-slate-600 italic">
                  {q.usage_guidance.join(" ")}
                </div>
              ) : null}
              {q.parameters?.length ? (
                <div className="mt-1.5 text-[10.5px] text-slate-500">
                  <span className="uppercase tracking-wide text-slate-400 font-semibold mr-1">
                    Parameters
                  </span>
                  <span className="font-mono">
                    {q.parameters.map((p) => p.name).join(", ")}
                  </span>
                </div>
              ) : null}
            </div>
          </details>
        </li>
      ))}
    </ul>
  );
}

function JoinList({ items }: { items: SerializedSpaceJoinSpec[] }) {
  return (
    <ul className="space-y-1">
      {items.map((j) => {
        const cardinality = j.sql?.find((s) => s.includes("--rt="))?.match(/--rt=(.+)--/)?.[1];
        const cardinalityLabel = cardinality
          ? cardinality
              .replace(/^FROM_RELATIONSHIP_TYPE_/, "")
              .replace(/_/g, " ")
              .toLowerCase()
          : null;
        return (
          <li key={j.id}>
            <details className="group border border-slate-100 rounded-md overflow-hidden bg-white">
              <summary className="flex items-start gap-2 px-2 py-1.5 cursor-pointer hover:bg-slate-50 select-none">
                <ChevronRight className="h-3.5 w-3.5 mt-0.5 shrink-0 text-slate-400 transition-transform group-open:rotate-90" />
                <div className="min-w-0 flex-1">
                  <div className="font-mono text-[11px] text-slate-700 truncate">
                    {j.left.identifier}
                    <span className="text-slate-400"> ↔ </span>
                    {j.right.identifier}
                  </div>
                  {cardinalityLabel ? (
                    <div className="mt-0.5 text-[10px] uppercase tracking-wide text-slate-400">
                      {cardinalityLabel}
                    </div>
                  ) : null}
                </div>
              </summary>
              {j.sql?.[0] ? (
                <div className="px-2 pb-2 pt-1 border-t border-slate-100 bg-slate-50/40">
                  <pre className="px-2 py-1.5 bg-white border border-slate-200 rounded font-mono text-[10.5px] text-slate-700 whitespace-pre overflow-x-auto leading-relaxed">
                    {prettifySql(j.sql[0])}
                  </pre>
                  {j.comment?.length ? (
                    <div className="mt-1.5 text-[11px] text-slate-600 italic">
                      {j.comment.join(" ")}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </details>
          </li>
        );
      })}
    </ul>
  );
}

function SnippetGroup({
  heading,
  items,
}: {
  heading: string;
  items: SerializedSpaceSnippet[];
}) {
  return (
    <div>
      <div className="mb-1.5">
        <h4 className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{heading}</h4>
      </div>
      <ul className="space-y-1">
        {items.map((s) => (
          <li key={s.id}>
            <details className="group border border-slate-100 rounded-md overflow-hidden bg-white">
              <summary className="flex items-start gap-2 px-2 py-1.5 cursor-pointer hover:bg-slate-50 select-none">
                <ChevronRight className="h-3.5 w-3.5 mt-0.5 shrink-0 text-slate-400 transition-transform group-open:rotate-90" />
                <div className="min-w-0 flex-1">
                  <div className="text-[12px] text-slate-800 truncate">
                    {s.display_name || s.alias || "(unnamed)"}
                  </div>
                  {s.synonyms?.length ? (
                    <div className="mt-0.5 text-[10.5px] text-slate-400 truncate">
                      aka {s.synonyms.join(", ")}
                    </div>
                  ) : null}
                </div>
              </summary>
              {s.sql?.[0] ? (
                <div className="px-2 pb-2 pt-1 border-t border-slate-100 bg-slate-50/40">
                  <pre className="px-2 py-1.5 bg-white border border-slate-200 rounded font-mono text-[10.5px] text-slate-700 whitespace-pre overflow-x-auto leading-relaxed">
                    {prettifySql(s.sql.join("\n"))}
                  </pre>
                  {s.comment?.length ? (
                    <div className="mt-1.5 text-[11px] text-slate-600 italic">
                      {s.comment.join(" ")}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Parse a Databricks-style error blob and present it as a focused message
 *  with collapsible raw details. The API wraps Databricks responses, so
 *  the Error.message is often a JSON string like:
 *    {"error_code":"PERMISSION_DENIED","message":"...","details":[...]}
 */
function DatabricksErrorPanel({ error }: { error: unknown }) {
  const raw = error instanceof Error ? error.message : String(error);
  let parsed: { error_code?: string; message?: string } | null = null;
  try {
    const obj = JSON.parse(raw) as { error_code?: string; message?: string };
    if (obj && (obj.error_code || obj.message)) parsed = obj;
  } catch {
    // not JSON — fall through with the raw string
  }

  // Friendlier framing for the common case (SP not granted on this space).
  let friendly = parsed?.message ?? raw;
  if (parsed?.error_code === "PERMISSION_DENIED") {
    friendly =
      "The app's service principal doesn't have CAN_EDIT permission on this Genie space. Grant it from the workspace-native Genie editor (Share → add the app SP with Can Edit).";
  }

  return (
    <div className="px-4 py-4">
      <div className="px-3 py-2 rounded-md bg-red-50 border border-red-200 text-[12.5px] text-red-800">
        <div className="font-medium mb-1">
          {parsed?.error_code ?? "Failed to load space"}
        </div>
        <div className="text-red-700 whitespace-pre-wrap break-words">{friendly}</div>
      </div>
      <details className="mt-2">
        <summary className="cursor-pointer text-[11px] text-slate-500 hover:text-slate-800 select-none">
          Show raw response
        </summary>
        <pre className="mt-1 px-3 py-2 bg-slate-50 border border-slate-200 rounded font-mono text-[10.5px] text-slate-600 whitespace-pre-wrap break-words overflow-x-auto">
          {raw}
        </pre>
      </details>
    </div>
  );
}
