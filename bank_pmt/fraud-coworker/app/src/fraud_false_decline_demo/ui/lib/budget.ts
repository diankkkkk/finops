// The AI budget requests and approvals (issue #82), over the generated client in lib/api.ts. The types are the generated
// ones; the functions unwrap the response body so the components read plain values.
import {
  approveBudgetRequest as approveRequest,
  getBudget as fetchBudget,
  getBudgetAdmin as fetchBudgetAdmin,
  requestBudget as askForBudget,
} from "@/lib/api";
import type { BudgetAdminOut, BudgetAdminRow, BudgetOut, BudgetRequestOut } from "@/lib/api";

export type Budget = BudgetOut;
export type BudgetRequest = BudgetRequestOut;
export type BudgetAdmin = BudgetAdminOut;
export type { BudgetAdminRow };

export const getBudget = async (): Promise<Budget> => (await fetchBudget()).data;

export const requestBudget = async (tokens: number, reason: string): Promise<BudgetRequest> =>
  (await askForBudget({ tokens, reason })).data;

export const approveBudgetRequest = async (requestId: string, reason: string): Promise<BudgetRequest> =>
  (await approveRequest({ budget_request_id: requestId }, { reason })).data;

export const getBudgetAdmin = async (): Promise<BudgetAdmin> => (await fetchBudgetAdmin()).data;
