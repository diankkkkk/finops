import { createFileRoute } from "@tanstack/react-router";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Plus, Trash2, Pencil, X, Play, Loader2, CheckCircle2, XCircle } from "lucide-react";
import {
  useListUseCasesSuspense,
  useCreateUseCase,
  useUpdateUseCase,
  useDeleteUseCase,
  useTriggerExtraction,
  getExtractionStatus,
  getActiveExtractionRuns,
  listUseCasesKey,
  type UseCaseIn,
  type UseCaseOut,
} from "@/lib/api";
import selector from "@/lib/selector";
import { toast } from "sonner";

export const Route = createFileRoute("/_app/use-cases/")({
  component: UseCasesPage,
});

const EMPTY_FORM: UseCaseIn = {
  name: "",
  description: "",
  source_catalog: "",
  source_schema: "",
  source_table: "mlflow_experiment_trace_otel_spans",
  verbosity: 0.5,
  prompt_guide: "",
  display_name: "",
  process_path: [],
  business_key_attribute: "",
  trace_tag_key: "",
  trace_tag_value: "",
};

type ExtractionState =
  | { status: "idle" }
  | { status: "triggering" }
  | { status: "running"; runId: number }
  | { status: "succeeded" }
  | { status: "failed"; message?: string };

const TERMINAL_STATES = new Set(["TERMINATED", "SKIPPED", "INTERNAL_ERROR"]);
const POLL_INTERVAL = 5000;
const STATUS_RESET_DELAY = 8000;

function useExtractionRunner() {
  const [states, setStates] = useState<Record<string, ExtractionState>>({});
  const pollTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const triggerMutation = useTriggerExtraction();

  const getState = useCallback(
    (name: string): ExtractionState => states[name] ?? { status: "idle" },
    [states],
  );

  const setState = useCallback((name: string, state: ExtractionState) => {
    setStates((prev) => ({ ...prev, [name]: state }));
  }, []);

  const clearAfterDelay = useCallback((name: string) => {
    pollTimers.current[name] = setTimeout(() => {
      setState(name, { status: "idle" });
    }, STATUS_RESET_DELAY);
  }, [setState]);

  const poll = useCallback(
    async (name: string, runId: number) => {
      try {
        const { data } = await getExtractionStatus({ run_id: runId });
        if (TERMINAL_STATES.has(data.state)) {
          if (data.result_state === "SUCCESS") {
            setState(name, { status: "succeeded" });
            toast.success(`Extraction completed for "${name}"`);
          } else {
            setState(name, { status: "failed", message: data.state_message ?? undefined });
            toast.error(`Extraction failed for "${name}"`, {
              description: data.state_message ?? undefined,
            });
          }
          clearAfterDelay(name);
          return;
        }
        pollTimers.current[name] = setTimeout(() => poll(name, runId), POLL_INTERVAL);
      } catch {
        pollTimers.current[name] = setTimeout(() => poll(name, runId), POLL_INTERVAL);
      }
    },
    [setState, clearAfterDelay],
  );

  const trigger = useCallback(
    (name: string) => {
      if (pollTimers.current[name]) clearTimeout(pollTimers.current[name]);
      setState(name, { status: "triggering" });

      triggerMutation.mutate(
        { use_case_name: name },
        {
          onSuccess: ({ data }) => {
            setState(name, { status: "running", runId: data.run_id });
            toast.info(`Extraction started for "${name}"`);
            pollTimers.current[name] = setTimeout(
              () => poll(name, data.run_id),
              POLL_INTERVAL,
            );
          },
          onError: (err) => {
            setState(name, { status: "failed", message: err.message });
            toast.error(`Failed to trigger extraction`, { description: err.message });
            clearAfterDelay(name);
          },
        },
      );
    },
    [triggerMutation, setState, poll, clearAfterDelay],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const { data: activeRuns } = await getActiveExtractionRuns();
        if (cancelled) return;
        for (const run of activeRuns) {
          const name = run.use_case_name;
          if (!name) continue;
          setState(name, { status: "running", runId: run.run_id });
          pollTimers.current[name] = setTimeout(
            () => poll(name, run.run_id),
            POLL_INTERVAL,
          );
        }
      } catch {
        // ignore — the page works fine without recovery
      }
    })();
    return () => {
      cancelled = true;
      for (const t of Object.values(pollTimers.current)) clearTimeout(t);
    };
  }, [setState, poll]);

  return { getState, trigger };
}

function ExtractionAction({
  name,
  state,
  onTrigger,
}: {
  name: string;
  state: ExtractionState;
  onTrigger: () => void;
}) {
  const busy = state.status === "triggering" || state.status === "running";

  if (state.status === "running" || state.status === "triggering") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--bg-subtle)] text-muted-foreground px-2.5 py-1 text-[11.5px] font-mono">
        <span className="w-1.5 h-1.5 rounded-full bg-[var(--yellow-600)] animate-pulse" />
        Running
      </span>
    );
  }

  if (state.status === "succeeded") {
    return (
      <span className="inline-flex items-center gap-1.5 text-[12.5px] text-[var(--green-700)]">
        <CheckCircle2 className="h-3.5 w-3.5" /> Done
      </span>
    );
  }

  if (state.status === "failed") {
    return (
      <button
        type="button"
        onClick={onTrigger}
        title={state.message ?? "Extraction failed -- click to retry"}
        className="inline-flex items-center gap-1.5 text-[12.5px] text-[var(--lava-700)] hover:underline"
      >
        <XCircle className="h-3.5 w-3.5" /> Retry
      </button>
    );
  }

  void name;
  void busy;

  return (
    <button
      type="button"
      onClick={onTrigger}
      className="inline-flex items-center gap-1.5 text-[12.5px] text-[var(--navy-800)] hover:underline"
      title="Run extraction for this use case"
    >
      <Play className="h-3 w-3" /> Run extraction
    </button>
  );
}

function UseCasesTable({
  onEdit,
  setCount,
}: {
  onEdit: (uc: UseCaseOut) => void;
  setCount: (n: number) => void;
}) {
  const { data: useCases } = useListUseCasesSuspense(selector());
  useEffect(() => {
    setCount(useCases.length);
  }, [useCases.length, setCount]);
  const queryClient = useQueryClient();
  const deleteMutation = useDeleteUseCase({
    mutation: {
      onSuccess: () => queryClient.invalidateQueries({ queryKey: listUseCasesKey() }),
    },
  });
  const { getState, trigger } = useExtractionRunner();

  if (useCases.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-16 text-center">
        <p className="text-sm text-muted-foreground">
          No use cases registered. Click <span className="font-medium">Register use case</span> to add one.
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border bg-card overflow-hidden">
      <table className="w-full text-[13.5px]">
        <thead>
          <tr className="text-left text-[11px] font-medium tracking-[0.08em] text-muted-foreground border-b">
            <th className="px-6 py-3">USE CASE</th>
            <th className="px-6 py-3">SOURCE</th>
            <th className="px-6 py-3">VERBOSITY</th>
            <th className="px-6 py-3 text-right">ACTIONS</th>
          </tr>
        </thead>
        <tbody>
          {useCases.map((uc) => {
            const extractState = getState(uc.name);
            const verbosity = uc.verbosity ?? 0.5;
            return (
              <tr key={uc.id} className="border-t hover:bg-[var(--bg-subtle)]/40">
                <td className="px-6 py-3 max-w-[320px]">
                  <div className="font-medium">{uc.name}</div>
                  {uc.process_path?.length ? (
                    <div className="text-muted-foreground text-[12px] mt-0.5">{uc.process_path.join(" → ")}</div>
                  ) : null}
                  {uc.description && (
                    <div className="text-muted-foreground text-[12.5px] mt-0.5">{uc.description}</div>
                  )}
                </td>
                <td className="px-6 py-3 font-mono text-[12px]">
                  {uc.source_catalog}.{uc.source_schema}.{uc.source_table}
                </td>
                <td className="px-6 py-3">
                  <div className="flex items-center gap-2">
                    <div className="w-14 h-1 rounded-full bg-[var(--bg-subtle)] overflow-hidden">
                      <div
                        className="h-full bg-[var(--lava-600)]"
                        style={{ width: `${verbosity * 100}%` }}
                      />
                    </div>
                    <span className="font-mono text-[12.5px]">{verbosity.toFixed(1)}</span>
                  </div>
                </td>
                <td className="px-6 py-3 text-right whitespace-nowrap">
                  <div className="inline-flex items-center gap-3">
                    <ExtractionAction
                      name={uc.name}
                      state={extractState}
                      onTrigger={() => trigger(uc.name)}
                    />
                    <button
                      type="button"
                      onClick={() => onEdit(uc)}
                      className="inline-flex items-center gap-1.5 text-[12.5px] text-muted-foreground hover:text-foreground"
                    >
                      <Pencil className="h-3 w-3" /> Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate({ params: { use_case_id: uc.id } })}
                      disabled={deleteMutation.isPending}
                      className="inline-flex items-center gap-1.5 text-[12.5px] text-[var(--lava-700)] hover:underline disabled:opacity-50"
                    >
                      <Trash2 className="h-3 w-3" /> Delete
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function UseCaseForm({
  editingUseCase,
  onClose,
}: {
  editingUseCase: UseCaseOut | null;
  onClose: () => void;
}) {
  const isEdit = editingUseCase !== null;
  const [form, setForm] = useState<UseCaseIn>(
    isEdit
      ? {
          name: editingUseCase.name,
          description: editingUseCase.description ?? "",
          source_catalog: editingUseCase.source_catalog,
          source_schema: editingUseCase.source_schema,
          source_table: editingUseCase.source_table,
          verbosity: editingUseCase.verbosity,
          prompt_guide: editingUseCase.prompt_guide,
          display_name: editingUseCase.display_name ?? "",
          process_path: editingUseCase.process_path ?? [],
          business_key_attribute: editingUseCase.business_key_attribute ?? "",
          trace_tag_key: editingUseCase.trace_tag_key ?? "",
          trace_tag_value: editingUseCase.trace_tag_value ?? "",
        }
      : { ...EMPTY_FORM },
  );
  const [error, setError] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const createMutation = useCreateUseCase({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: listUseCasesKey() });
        onClose();
      },
      onError: (err) => setError(err.message),
    },
  });

  const updateMutation = useUpdateUseCase({
    mutation: {
      onSuccess: () => {
        queryClient.invalidateQueries({ queryKey: listUseCasesKey() });
        onClose();
      },
      onError: (err) => setError(err.message),
    },
  });

  const isPending = createMutation.isPending || updateMutation.isPending;

  const update = (field: keyof UseCaseIn, value: string | number | string[]) =>
    setForm((prev) => ({ ...prev, [field]: value }));

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!form.name.trim() || !form.source_catalog.trim() || !form.source_schema.trim()) {
      setError("Name, Source Catalog, and Source Schema are required.");
      return;
    }
    if (Boolean(form.trace_tag_key?.trim()) !== Boolean(form.trace_tag_value?.trim())) {
      setError("Trace tag key and value must either both be set or both be blank.");
      return;
    }
    if (isEdit) {
      updateMutation.mutate({ params: { use_case_id: editingUseCase.id }, data: form });
    } else {
      createMutation.mutate(form);
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between pb-3">
        <CardTitle className="text-lg">{isEdit ? "Edit use case" : "Register use case"}</CardTitle>
        <Button variant="ghost" size="sm" onClick={onClose}>
          <X className="h-4 w-4" />
        </Button>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="text-sm font-medium mb-1 block">Name *</label>
            <Input
              value={form.name}
              onChange={(e) => update("name", e.target.value)}
              placeholder="e.g. Credit Evaluation Agentic System"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="text-sm font-medium mb-1 block">Description</label>
            <Input
              value={form.description ?? ""}
              onChange={(e) => update("description", e.target.value)}
              placeholder="What does this agent do?"
            />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Source Catalog *</label>
            <Input
              value={form.source_catalog}
              onChange={(e) => update("source_catalog", e.target.value)}
              placeholder="e.g. michael_uryukin"
            />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Source Schema *</label>
            <Input
              value={form.source_schema}
              onChange={(e) => update("source_schema", e.target.value)}
              placeholder="e.g. agent_ledger"
            />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Source Table</label>
            <Input
              value={form.source_table ?? "mlflow_experiment_trace_otel_spans"}
              onChange={(e) => update("source_table", e.target.value)}
            />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Verbosity (0-1)</label>
            <Input
              type="number"
              step="0.1"
              min="0"
              max="1"
              value={form.verbosity ?? 0.5}
              onChange={(e) => update("verbosity", parseFloat(e.target.value))}
            />
          </div>
          <div className="sm:col-span-2">
            <label className="text-sm font-medium mb-1 block">Prompt Guide</label>
            <Input
              value={form.prompt_guide ?? ""}
              onChange={(e) => update("prompt_guide", e.target.value)}
              placeholder="Additional extraction instructions, domain terminology, etc."
            />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Display name</label>
            <Input value={form.display_name ?? ""} onChange={(e) => update("display_name", e.target.value)} />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Business key attribute</label>
            <Input value={form.business_key_attribute ?? ""} onChange={(e) => update("business_key_attribute", e.target.value)} placeholder="e.g. application_id" />
          </div>
          <div className="sm:col-span-2">
            <label className="text-sm font-medium mb-1 block">Process hierarchy</label>
            <Input
              value={(form.process_path ?? []).join(" > ")}
              onChange={(e) => update("process_path", e.target.value.split(">").map((part) => part.trim()).filter(Boolean))}
              placeholder="Unit > Sub-unit > Process"
            />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Trace tag key</label>
            <Input value={form.trace_tag_key ?? ""} onChange={(e) => update("trace_tag_key", e.target.value)} />
          </div>
          <div>
            <label className="text-sm font-medium mb-1 block">Trace tag value</label>
            <Input value={form.trace_tag_value ?? ""} onChange={(e) => update("trace_tag_value", e.target.value)} />
          </div>
          {error && (
            <p className="sm:col-span-2 text-sm text-destructive">{error}</p>
          )}
          <div className="sm:col-span-2 flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={isPending}
              className="bg-[var(--lava-600)] hover:bg-[var(--lava-700)] text-white"
            >
              {isPending ? (
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {isEdit ? "Saving..." : "Registering..."}
                </span>
              ) : (
                isEdit ? "Save" : "Register"
              )}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

function TableSkeleton() {
  return (
    <div className="space-y-3">
      <Skeleton className="h-12 w-[480px]" />
      <Skeleton className="h-4 w-[640px]" />
      <Skeleton className="h-[280px] rounded-xl" />
    </div>
  );
}

function UseCasesPage() {
  const [formState, setFormState] = useState<{ open: boolean; editing: UseCaseOut | null }>({
    open: false,
    editing: null,
  });
  const [count, setCount] = useState<number | null>(null);

  return (
    <div className="flex flex-col gap-8">
      <header className="grid grid-cols-1 md:grid-cols-[1fr_auto] items-end gap-12">
        <div>
          <div className="eyebrow mb-3">SETTINGS · USE CASES</div>
          <h1 className="display-headline mb-3">
            Register the agents the <em>ledger watches.</em>
          </h1>
          <p className="text-[15px] leading-[1.6] text-muted-foreground max-w-[680px]">
            A use case binds an agent to its trace table and the prompt rules
            the extraction pipeline runs against it. Once registered, every
            run shows up in the ledger automatically.
          </p>
        </div>
        <div className="flex flex-col items-end gap-3.5 pb-1">
          <div className="flex items-stretch gap-4">
            <div className="w-[3px] bg-[var(--lava-600)] rounded-sm" />
            <div>
              <div className="eyebrow-muted mb-1.5">REGISTERED AGENTS</div>
              <div
                style={{ fontFamily: "var(--font-serif)" }}
                className="text-[36px] leading-none tracking-[-0.015em]"
              >
                {count ?? "—"}
              </div>
            </div>
          </div>
          {!formState.open && (
            <Button
              onClick={() => setFormState({ open: true, editing: null })}
              className="bg-[var(--lava-600)] hover:bg-[var(--lava-700)] text-white"
            >
              <Plus className="h-3.5 w-3.5 mr-1.5" /> Register use case
            </Button>
          )}
        </div>
      </header>

      {formState.open && (
        <UseCaseForm
          editingUseCase={formState.editing}
          onClose={() => setFormState({ open: false, editing: null })}
        />
      )}

      <Suspense fallback={<TableSkeleton />}>
        <UseCasesTable
          onEdit={(uc) => setFormState({ open: true, editing: uc })}
          setCount={setCount}
        />
      </Suspense>
    </div>
  );
}
