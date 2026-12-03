// The page bar (review finding 7): it is busy only while a query waits for its first data, or a write is in flight. A
// background refetch of a query that already has data does not light it.
import { act, renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider, useMutation, useQuery } from "@tanstack/react-query";
import type React from "react";
import { describe, expect, it } from "vitest";

import { useFirstDataWaiting, useShellBusy } from "@/components/fraud/staged";

/** React Query batches its notifications on a timer: let them land before the bar is read. */
async function settle() {
  await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
}

function gate<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => { resolve = r; });
  return { promise, resolve };
}

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const gates: ReturnType<typeof gate<number>>[] = [];
  const writes: ReturnType<typeof gate<number>>[] = [];
  const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  const hook = renderHook(() => {
    const q = useQuery({
      queryKey: ["background"],
      queryFn: () => {
        const g = gate<number>();
        gates.push(g);
        return g.promise;
      },
    });
    const write = useMutation({
      mutationFn: () => {
        const g = gate<number>();
        writes.push(g);
        return g.promise;
      },
    });
    return { busy: useShellBusy(useFirstDataWaiting().waiting), q, write };
  }, { wrapper });
  return { ...hook, client, gates, writes };
}

describe("the page bar", () => {
  it("a first load lights the bar until the data lands", async () => {
    const { result, gates } = setup();
    expect(result.current.busy).toBe(true);
    await act(async () => { gates[0].resolve(1); });
    await settle();
    expect(result.current.busy).toBe(false);
  });

  it("a background refetch of a query that already has data does not light the bar", async () => {
    const { result, client, gates } = setup();
    await act(async () => { gates[0].resolve(1); });
    await settle();
    expect(result.current.busy).toBe(false);
    await act(async () => { void client.refetchQueries({ queryKey: ["background"] }); });
    await settle();
    expect(gates).toHaveLength(2); // the poll really went out
    expect(result.current.busy).toBe(false);
    await act(async () => { gates[1].resolve(2); });
    await settle();
    expect(result.current.busy).toBe(false);
  });

  it("a write in flight lights the bar until it settles", async () => {
    const { result, writes, gates } = setup();
    await act(async () => { gates[0].resolve(1); });
    await settle();
    await act(async () => { void result.current.write.mutate(); });
    await settle();
    expect(result.current.busy).toBe(true);
    await act(async () => { writes[0].resolve(3); });
    await settle();
    expect(result.current.busy).toBe(false);
  });
});

describe("the page bar's busy flag is the one the shell computed", () => {
  it("follows the waiting flag it is given: a caller that says nothing waits does not light the bar", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: React.ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    const { result } = renderHook(() => {
      useQuery({ queryKey: ["pending"], queryFn: () => new Promise<number>(() => {}) });
      return useShellBusy(false);
    }, { wrapper });
    await settle();
    expect(result.current).toBe(false);
  });
});
