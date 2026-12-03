import { useQuery, useSuspenseQuery, useMutation } from "@tanstack/react-query";
import type { UseQueryOptions, UseSuspenseQueryOptions, UseMutationOptions } from "@tanstack/react-query";

export interface AgentStepOut {
  data_sources?: string[];
  evidence_quotes?: EvidenceQuote[];
  inputs_summary?: string | null;
  key_facts?: string[];
  model_name?: string | null;
  output_summary?: string | null;
  parent_steps?: string[];
  reasoning?: string | null;
  session_id: string;
  source_span_ids?: string[];
  step_id: string;
  step_name: string;
  step_number: number;
  step_run_timestamp?: string | null;
  step_type?: string | null;
}

export interface AgentSummaryOut {
  agent_run_timestamp?: string | null;
  created_at?: string | null;
  llm_call_count?: number | null;
  model_name?: string | null;
  parent_run_id?: string | null;
  retry_count?: number;
  session_id: string;
  status?: string;
  summary?: string | null;
  total_duration_ms?: number | null;
  total_input_tokens?: number | null;
  total_output_tokens?: number | null;
  total_tokens?: number | null;
  use_case_name?: string | null;
}

export interface CaseOut {
  agent_run_timestamp?: string | null;
  created_at?: string | null;
  parent_run_id?: string | null;
  retry_count?: number;
  session_id: string;
  status?: string;
  use_case_name?: string | null;
  display_name?: string | null;
  process_path?: string[];
  business_key?: string | null;
  initial_outcome?: string | null;
  current_outcome?: string | null;
  decision_actor?: string | null;
  decided_at?: string | null;
  requires_human?: boolean | null;
  human_review_state?: string;
  decision_event_count?: number;
}

export interface DecisionEventOut {
  session_id: string;
  event_seq: number;
  actor?: string | null;
  outcome?: string | null;
  confidence?: number | null;
  supersedes?: number | null;
  attributes?: Record<string, string>;
  decided_at?: string | null;
}

export interface ComplexValue {
  display?: string | null;
  primary?: boolean | null;
  ref?: string | null;
  type?: string | null;
  value?: string | null;
}

export interface EvidenceQuote {
  field: string;
  span_id: string;
  span_name: string;
  text: string;
  trace_id: string;
}

export interface ExtractRequestBody {
  use_case_name?: string;
}

export interface GenieContentBody {
  content?: string;
}

export interface GraphEdgeOut {
  source: string;
  target: string;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface Name {
  family_name?: string | null;
  given_name?: string | null;
}

export interface SpanDetailOut {
  end_time_unix_nano?: number | null;
  function_name?: string | null;
  inputs?: string | null;
  model_name?: string | null;
  name: string;
  outputs?: string | null;
  session_id: string;
  span_id: string;
  span_type?: string | null;
  start_time_unix_nano?: number | null;
  trace_id: string;
}

export interface TraceGraphOut {
  edges: GraphEdgeOut[];
  session_id: string;
  steps: AgentStepOut[];
  summary?: string | null;
}

export interface UseCaseIn {
  description?: string | null;
  name: string;
  prompt_guide?: string;
  source_catalog: string;
  source_schema: string;
  source_table?: string;
  verbosity?: number;
  display_name?: string | null;
  process_path?: string[];
  business_key_attribute?: string | null;
  trace_tag_key?: string | null;
  trace_tag_value?: string | null;
}

export interface UseCaseOut {
  created_at?: string | null;
  description?: string | null;
  id: number;
  name: string;
  prompt_guide: string;
  source_catalog: string;
  source_schema: string;
  source_table: string;
  updated_at?: string | null;
  verbosity: number;
  display_name?: string | null;
  process_path?: string[];
  business_key_attribute?: string | null;
  trace_tag_key?: string | null;
  trace_tag_value?: string | null;
}

export interface User {
  active?: boolean | null;
  display_name?: string | null;
  emails?: ComplexValue[] | null;
  entitlements?: ComplexValue[] | null;
  external_id?: string | null;
  groups?: ComplexValue[] | null;
  id?: string | null;
  name?: Name | null;
  roles?: ComplexValue[] | null;
  schemas?: UserSchema[] | null;
  user_name?: string | null;
}

export const UserSchema = {
  "urn:ietf:params:scim:schemas:core:2.0:User": "urn:ietf:params:scim:schemas:core:2.0:User",
  "urn:ietf:params:scim:schemas:extension:workspace:2.0:User": "urn:ietf:params:scim:schemas:extension:workspace:2.0:User",
} as const;

export type UserSchema = (typeof UserSchema)[keyof typeof UserSchema];

export interface ValidationError {
  ctx?: Record<string, unknown>;
  input?: unknown;
  loc: (string | number)[];
  msg: string;
  type: string;
}

export interface VersionOut {
  version: string;
}

export interface GetVolumeFileParams {
  file_path: string;
}

export interface ListCasesParams {
  use_case_name?: string | null;
  limit?: number;
  offset?: number;
}

export interface CurrentUserParams {
  "X-Forwarded-Access-Token"?: string | null;
}

export interface GetExtractionStatusParams {
  run_id: number;
}

export interface GenieSendMessageParams {
  conversation_id: string;
}

export interface GenieGetMessageParams {
  conversation_id: string;
  message_id: string;
}

export interface ListReviewCasesParams {
  use_case_name?: string | null;
  limit?: number;
  offset?: number;
}

export interface CompleteReviewCaseParams {
  session_id: string;
}

export interface DeleteReviewCaseParams {
  session_id: string;
}

export interface ExtendReviewCaseParams {
  session_id: string;
}

export interface GetTraceGraphParams {
  session_id: string;
}

export interface GetSpanDetailParams {
  session_id: string;
  span_id: string;
}

export interface GetTraceStepsParams {
  session_id: string;
}

export interface GetTraceDecisionsParams {
  session_id: string;
}

export interface GetTraceSummaryParams {
  session_id: string;
}

export interface UpdateUseCaseParams {
  use_case_id: number;
}

export interface DeleteUseCaseParams {
  use_case_id: number;
}

export class ApiError extends Error {
  status: number;
  statusText: string;
  body: unknown;

  constructor(status: number, statusText: string, body: unknown) {
    super(`HTTP ${status}: ${statusText}`);
    this.name = "ApiError";
    this.status = status;
    this.statusText = statusText;
    this.body = body;
  }
}

export const getVolumeFile = async (params: GetVolumeFileParams, options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch(`/api/Volumes/${params.file_path}`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getVolumeFileKey = (params?: GetVolumeFileParams) => {
  return ["/api/Volumes/{file_path}", params] as const;
};

export function useGetVolumeFile<TData = { data: unknown }>(options: { params: GetVolumeFileParams; query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getVolumeFileKey(options.params), queryFn: () => getVolumeFile(options.params), ...options?.query });
}

export function useGetVolumeFileSuspense<TData = { data: unknown }>(options: { params: GetVolumeFileParams; query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getVolumeFileKey(options.params), queryFn: () => getVolumeFile(options.params), ...options?.query });
}

export const listCases = async (params?: ListCasesParams, options?: RequestInit): Promise<{ data: CaseOut[] }> => {
  const searchParams = new URLSearchParams();
  if (params?.use_case_name != null) searchParams.set("use_case_name", String(params?.use_case_name));
  if (params?.limit != null) searchParams.set("limit", String(params?.limit));
  if (params?.offset != null) searchParams.set("offset", String(params?.offset));
  const queryString = searchParams.toString();
  const url = queryString ? `/api/cases?${queryString}` : `/api/cases`;
  const res = await fetch(url, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const listCasesKey = (params?: ListCasesParams) => {
  return ["/api/cases", params] as const;
};

export function useListCases<TData = { data: CaseOut[] }>(options?: { params?: ListCasesParams; query?: Omit<UseQueryOptions<{ data: CaseOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: listCasesKey(options?.params), queryFn: () => listCases(options?.params), ...options?.query });
}

export function useListCasesSuspense<TData = { data: CaseOut[] }>(options?: { params?: ListCasesParams; query?: Omit<UseSuspenseQueryOptions<{ data: CaseOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: listCasesKey(options?.params), queryFn: () => listCases(options?.params), ...options?.query });
}

export const currentUser = async (params?: CurrentUserParams, options?: RequestInit): Promise<{ data: User }> => {
  const res = await fetch("/api/current-user", { ...options, method: "GET", headers: { ...(params?.["X-Forwarded-Access-Token"] != null && { "X-Forwarded-Access-Token": params["X-Forwarded-Access-Token"] }), ...options?.headers } });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const currentUserKey = (params?: CurrentUserParams) => {
  return ["/api/current-user", params] as const;
};

export function useCurrentUser<TData = { data: User }>(options?: { params?: CurrentUserParams; query?: Omit<UseQueryOptions<{ data: User }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: currentUserKey(options?.params), queryFn: () => currentUser(options?.params), ...options?.query });
}

export function useCurrentUserSuspense<TData = { data: User }>(options?: { params?: CurrentUserParams; query?: Omit<UseSuspenseQueryOptions<{ data: User }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: currentUserKey(options?.params), queryFn: () => currentUser(options?.params), ...options?.query });
}

export const triggerExtraction = async (data: ExtractRequestBody, options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch("/api/extract", { ...options, method: "POST", headers: { "Content-Type": "application/json", ...options?.headers }, body: JSON.stringify(data) });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export function useTriggerExtraction(options?: { mutation?: UseMutationOptions<{ data: unknown }, ApiError, ExtractRequestBody> }) {
  return useMutation({ mutationFn: (data) => triggerExtraction(data), ...options?.mutation });
}

export const getActiveExtractionRuns = async (options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch("/api/extract/active", { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getActiveExtractionRunsKey = () => {
  return ["/api/extract/active"] as const;
};

export function useGetActiveExtractionRuns<TData = { data: unknown }>(options?: { query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getActiveExtractionRunsKey(), queryFn: () => getActiveExtractionRuns(), ...options?.query });
}

export function useGetActiveExtractionRunsSuspense<TData = { data: unknown }>(options?: { query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getActiveExtractionRunsKey(), queryFn: () => getActiveExtractionRuns(), ...options?.query });
}

export const getExtractionStatus = async (params: GetExtractionStatusParams, options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch(`/api/extract/${params.run_id}/status`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getExtractionStatusKey = (params?: GetExtractionStatusParams) => {
  return ["/api/extract/{run_id}/status", params] as const;
};

export function useGetExtractionStatus<TData = { data: unknown }>(options: { params: GetExtractionStatusParams; query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getExtractionStatusKey(options.params), queryFn: () => getExtractionStatus(options.params), ...options?.query });
}

export function useGetExtractionStatusSuspense<TData = { data: unknown }>(options: { params: GetExtractionStatusParams; query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getExtractionStatusKey(options.params), queryFn: () => getExtractionStatus(options.params), ...options?.query });
}

export const genieConfig = async (options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch("/api/genie/config", { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const genieConfigKey = () => {
  return ["/api/genie/config"] as const;
};

export function useGenieConfig<TData = { data: unknown }>(options?: { query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: genieConfigKey(), queryFn: () => genieConfig(), ...options?.query });
}

export function useGenieConfigSuspense<TData = { data: unknown }>(options?: { query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: genieConfigKey(), queryFn: () => genieConfig(), ...options?.query });
}

export const genieSendMessage = async (params: GenieSendMessageParams, data: GenieContentBody, options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch(`/api/genie/conversations/${params.conversation_id}/messages`, { ...options, method: "POST", headers: { "Content-Type": "application/json", ...options?.headers }, body: JSON.stringify(data) });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export function useGenieSendMessage(options?: { mutation?: UseMutationOptions<{ data: unknown }, ApiError, { params: GenieSendMessageParams; data: GenieContentBody }> }) {
  return useMutation({ mutationFn: (vars) => genieSendMessage(vars.params, vars.data), ...options?.mutation });
}

export const genieGetMessage = async (params: GenieGetMessageParams, options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch(`/api/genie/conversations/${params.conversation_id}/messages/${params.message_id}`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const genieGetMessageKey = (params?: GenieGetMessageParams) => {
  return ["/api/genie/conversations/{conversation_id}/messages/{message_id}", params] as const;
};

export function useGenieGetMessage<TData = { data: unknown }>(options: { params: GenieGetMessageParams; query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: genieGetMessageKey(options.params), queryFn: () => genieGetMessage(options.params), ...options?.query });
}

export function useGenieGetMessageSuspense<TData = { data: unknown }>(options: { params: GenieGetMessageParams; query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: genieGetMessageKey(options.params), queryFn: () => genieGetMessage(options.params), ...options?.query });
}

export const genieSampleQuestions = async (options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch("/api/genie/sample-questions", { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const genieSampleQuestionsKey = () => {
  return ["/api/genie/sample-questions"] as const;
};

export function useGenieSampleQuestions<TData = { data: unknown }>(options?: { query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: genieSampleQuestionsKey(), queryFn: () => genieSampleQuestions(), ...options?.query });
}

export function useGenieSampleQuestionsSuspense<TData = { data: unknown }>(options?: { query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: genieSampleQuestionsKey(), queryFn: () => genieSampleQuestions(), ...options?.query });
}

export const genieStartConversation = async (data: GenieContentBody, options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch("/api/genie/start-conversation", { ...options, method: "POST", headers: { "Content-Type": "application/json", ...options?.headers }, body: JSON.stringify(data) });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export function useGenieStartConversation(options?: { mutation?: UseMutationOptions<{ data: unknown }, ApiError, GenieContentBody> }) {
  return useMutation({ mutationFn: (data) => genieStartConversation(data), ...options?.mutation });
}

export const listReviewCases = async (params?: ListReviewCasesParams, options?: RequestInit): Promise<{ data: CaseOut[] }> => {
  const searchParams = new URLSearchParams();
  if (params?.use_case_name != null) searchParams.set("use_case_name", String(params?.use_case_name));
  if (params?.limit != null) searchParams.set("limit", String(params?.limit));
  if (params?.offset != null) searchParams.set("offset", String(params?.offset));
  const queryString = searchParams.toString();
  const url = queryString ? `/api/review?${queryString}` : `/api/review`;
  const res = await fetch(url, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const listReviewCasesKey = (params?: ListReviewCasesParams) => {
  return ["/api/review", params] as const;
};

export function useListReviewCases<TData = { data: CaseOut[] }>(options?: { params?: ListReviewCasesParams; query?: Omit<UseQueryOptions<{ data: CaseOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: listReviewCasesKey(options?.params), queryFn: () => listReviewCases(options?.params), ...options?.query });
}

export function useListReviewCasesSuspense<TData = { data: CaseOut[] }>(options?: { params?: ListReviewCasesParams; query?: Omit<UseSuspenseQueryOptions<{ data: CaseOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: listReviewCasesKey(options?.params), queryFn: () => listReviewCases(options?.params), ...options?.query });
}

export const countReviewCases = async (options?: RequestInit): Promise<{ data: unknown }> => {
  const res = await fetch("/api/review/count", { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const countReviewCasesKey = () => {
  return ["/api/review/count"] as const;
};

export function useCountReviewCases<TData = { data: unknown }>(options?: { query?: Omit<UseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: countReviewCasesKey(), queryFn: () => countReviewCases(), ...options?.query });
}

export function useCountReviewCasesSuspense<TData = { data: unknown }>(options?: { query?: Omit<UseSuspenseQueryOptions<{ data: unknown }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: countReviewCasesKey(), queryFn: () => countReviewCases(), ...options?.query });
}

export const completeReviewCase = async (params: CompleteReviewCaseParams, options?: RequestInit): Promise<void> => {
  const res = await fetch(`/api/review/${params.session_id}/complete`, { ...options, method: "POST" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return;
};

export function useCompleteReviewCase(options?: { mutation?: UseMutationOptions<void, ApiError, { params: CompleteReviewCaseParams }> }) {
  return useMutation({ mutationFn: (vars) => completeReviewCase(vars.params), ...options?.mutation });
}

export const deleteReviewCase = async (params: DeleteReviewCaseParams, options?: RequestInit): Promise<void> => {
  const res = await fetch(`/api/review/${params.session_id}/delete`, { ...options, method: "POST" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return;
};

export function useDeleteReviewCase(options?: { mutation?: UseMutationOptions<void, ApiError, { params: DeleteReviewCaseParams }> }) {
  return useMutation({ mutationFn: (vars) => deleteReviewCase(vars.params), ...options?.mutation });
}

export const extendReviewCase = async (params: ExtendReviewCaseParams, options?: RequestInit): Promise<void> => {
  const res = await fetch(`/api/review/${params.session_id}/extend`, { ...options, method: "POST" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return;
};

export function useExtendReviewCase(options?: { mutation?: UseMutationOptions<void, ApiError, { params: ExtendReviewCaseParams }> }) {
  return useMutation({ mutationFn: (vars) => extendReviewCase(vars.params), ...options?.mutation });
}

export const getTraceGraph = async (params: GetTraceGraphParams, options?: RequestInit): Promise<{ data: TraceGraphOut }> => {
  const res = await fetch(`/api/sessions/${params.session_id}/graph`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getTraceGraphKey = (params?: GetTraceGraphParams) => {
  return ["/api/sessions/{session_id}/graph", params] as const;
};

export function useGetTraceGraph<TData = { data: TraceGraphOut }>(options: { params: GetTraceGraphParams; query?: Omit<UseQueryOptions<{ data: TraceGraphOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getTraceGraphKey(options.params), queryFn: () => getTraceGraph(options.params), ...options?.query });
}

export function useGetTraceGraphSuspense<TData = { data: TraceGraphOut }>(options: { params: GetTraceGraphParams; query?: Omit<UseSuspenseQueryOptions<{ data: TraceGraphOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getTraceGraphKey(options.params), queryFn: () => getTraceGraph(options.params), ...options?.query });
}

export const getSpanDetail = async (params: GetSpanDetailParams, options?: RequestInit): Promise<{ data: SpanDetailOut }> => {
  const res = await fetch(`/api/sessions/${params.session_id}/spans/${params.span_id}`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getSpanDetailKey = (params?: GetSpanDetailParams) => {
  return ["/api/sessions/{session_id}/spans/{span_id}", params] as const;
};

export function useGetSpanDetail<TData = { data: SpanDetailOut }>(options: { params: GetSpanDetailParams; query?: Omit<UseQueryOptions<{ data: SpanDetailOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getSpanDetailKey(options.params), queryFn: () => getSpanDetail(options.params), ...options?.query });
}

export function useGetSpanDetailSuspense<TData = { data: SpanDetailOut }>(options: { params: GetSpanDetailParams; query?: Omit<UseSuspenseQueryOptions<{ data: SpanDetailOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getSpanDetailKey(options.params), queryFn: () => getSpanDetail(options.params), ...options?.query });
}

export const getTraceSteps = async (params: GetTraceStepsParams, options?: RequestInit): Promise<{ data: AgentStepOut[] }> => {
  const res = await fetch(`/api/sessions/${params.session_id}/steps`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getTraceStepsKey = (params?: GetTraceStepsParams) => {
  return ["/api/sessions/{session_id}/steps", params] as const;
};

export function useGetTraceSteps<TData = { data: AgentStepOut[] }>(options: { params: GetTraceStepsParams; query?: Omit<UseQueryOptions<{ data: AgentStepOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getTraceStepsKey(options.params), queryFn: () => getTraceSteps(options.params), ...options?.query });
}

export function useGetTraceStepsSuspense<TData = { data: AgentStepOut[] }>(options: { params: GetTraceStepsParams; query?: Omit<UseSuspenseQueryOptions<{ data: AgentStepOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getTraceStepsKey(options.params), queryFn: () => getTraceSteps(options.params), ...options?.query });
}

export const getTraceDecisions = async (params: GetTraceDecisionsParams, options?: RequestInit): Promise<{ data: DecisionEventOut[] }> => {
  const res = await fetch(`/api/sessions/${params.session_id}/decisions`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getTraceDecisionsKey = (params?: GetTraceDecisionsParams) => {
  return ["/api/sessions/{session_id}/decisions", params] as const;
};

export function useGetTraceDecisionsSuspense<TData = { data: DecisionEventOut[] }>(options: { params: GetTraceDecisionsParams; query?: Omit<UseSuspenseQueryOptions<{ data: DecisionEventOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getTraceDecisionsKey(options.params), queryFn: () => getTraceDecisions(options.params), ...options?.query });
}

export const getTraceSummary = async (params: GetTraceSummaryParams, options?: RequestInit): Promise<{ data: AgentSummaryOut }> => {
  const res = await fetch(`/api/sessions/${params.session_id}/summary`, { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const getTraceSummaryKey = (params?: GetTraceSummaryParams) => {
  return ["/api/sessions/{session_id}/summary", params] as const;
};

export function useGetTraceSummary<TData = { data: AgentSummaryOut }>(options: { params: GetTraceSummaryParams; query?: Omit<UseQueryOptions<{ data: AgentSummaryOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: getTraceSummaryKey(options.params), queryFn: () => getTraceSummary(options.params), ...options?.query });
}

export function useGetTraceSummarySuspense<TData = { data: AgentSummaryOut }>(options: { params: GetTraceSummaryParams; query?: Omit<UseSuspenseQueryOptions<{ data: AgentSummaryOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: getTraceSummaryKey(options.params), queryFn: () => getTraceSummary(options.params), ...options?.query });
}

export const listUseCases = async (options?: RequestInit): Promise<{ data: UseCaseOut[] }> => {
  const res = await fetch("/api/use-cases", { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const listUseCasesKey = () => {
  return ["/api/use-cases"] as const;
};

export function useListUseCases<TData = { data: UseCaseOut[] }>(options?: { query?: Omit<UseQueryOptions<{ data: UseCaseOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: listUseCasesKey(), queryFn: () => listUseCases(), ...options?.query });
}

export function useListUseCasesSuspense<TData = { data: UseCaseOut[] }>(options?: { query?: Omit<UseSuspenseQueryOptions<{ data: UseCaseOut[] }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: listUseCasesKey(), queryFn: () => listUseCases(), ...options?.query });
}

export const createUseCase = async (data: UseCaseIn, options?: RequestInit): Promise<{ data: UseCaseOut }> => {
  const res = await fetch("/api/use-cases", { ...options, method: "POST", headers: { "Content-Type": "application/json", ...options?.headers }, body: JSON.stringify(data) });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export function useCreateUseCase(options?: { mutation?: UseMutationOptions<{ data: UseCaseOut }, ApiError, UseCaseIn> }) {
  return useMutation({ mutationFn: (data) => createUseCase(data), ...options?.mutation });
}

export const updateUseCase = async (params: UpdateUseCaseParams, data: UseCaseIn, options?: RequestInit): Promise<{ data: UseCaseOut }> => {
  const res = await fetch(`/api/use-cases/${params.use_case_id}`, { ...options, method: "PUT", headers: { "Content-Type": "application/json", ...options?.headers }, body: JSON.stringify(data) });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export function useUpdateUseCase(options?: { mutation?: UseMutationOptions<{ data: UseCaseOut }, ApiError, { params: UpdateUseCaseParams; data: UseCaseIn }> }) {
  return useMutation({ mutationFn: (vars) => updateUseCase(vars.params, vars.data), ...options?.mutation });
}

export const deleteUseCase = async (params: DeleteUseCaseParams, options?: RequestInit): Promise<void> => {
  const res = await fetch(`/api/use-cases/${params.use_case_id}`, { ...options, method: "DELETE" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return;
};

export function useDeleteUseCase(options?: { mutation?: UseMutationOptions<void, ApiError, { params: DeleteUseCaseParams }> }) {
  return useMutation({ mutationFn: (vars) => deleteUseCase(vars.params), ...options?.mutation });
}

export const version = async (options?: RequestInit): Promise<{ data: VersionOut }> => {
  const res = await fetch("/api/version", { ...options, method: "GET" });
  if (!res.ok) {
    const body = await res.text();
    let parsed: unknown;
    try { parsed = JSON.parse(body); } catch { parsed = body; }
    throw new ApiError(res.status, res.statusText, parsed);
  }
  return { data: await res.json() };
};

export const versionKey = () => {
  return ["/api/version"] as const;
};

export function useVersion<TData = { data: VersionOut }>(options?: { query?: Omit<UseQueryOptions<{ data: VersionOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useQuery({ queryKey: versionKey(), queryFn: () => version(), ...options?.query });
}

export function useVersionSuspense<TData = { data: VersionOut }>(options?: { query?: Omit<UseSuspenseQueryOptions<{ data: VersionOut }, ApiError, TData>, "queryKey" | "queryFn"> }) {
  return useSuspenseQuery({ queryKey: versionKey(), queryFn: () => version(), ...options?.query });
}
