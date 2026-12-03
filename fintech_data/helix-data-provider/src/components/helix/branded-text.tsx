"use client";

import { Children, cloneElement, isValidElement, ReactNode } from "react";
import { useBrand } from "@/components/helix/brand-context";

/**
 * Renders descendants with every occurrence of the literal brand
 * placeholder "Helix" swapped for the current brand name (configurable
 * in Demo Setup). The walk is fully recursive — wrapping a whole
 * subtree, including nested elements, lists, ReactMarkdown output,
 * arbitrary depth, just works.
 *
 * Two consumer patterns:
 *  1. Wrap a leaf literal:  `<BrandedText>Helix publishes once...</BrandedText>`
 *  2. Wrap an entire region/page: `<BrandedText><WholeSection /></BrandedText>`
 *     and every "Helix" inside re-skins live.
 *
 * The swap is word-bounded (`\bHelix\b`) so identifiers like
 * `HelixShell` in code (rare in user-visible output) and CSS classes
 * containing the substring stay intact.
 */
export function BrandedText({ children }: { children: ReactNode }) {
  const { brand } = useBrand();
  return <>{transform(children, brand.name)}</>;
}

/** Bare helper for callers who only have a string in hand (e.g., a
 *  template literal handed to ReactMarkdown). */
export function useBrandedString(input: string): string {
  const { brand } = useBrand();
  return swap(input, brand.name);
}

function transform(node: ReactNode, name: string): ReactNode {
  if (node == null || typeof node === "boolean") return node;
  if (typeof node === "string") return swap(node, name);
  if (typeof node === "number") return node;
  if (Array.isArray(node)) {
    return Children.map(node, (child, i) => {
      const t = transform(child, name);
      return typeof t === "string" ? <span key={i}>{t}</span> : t;
    });
  }
  if (isValidElement(node)) {
    const el = node as React.ReactElement<{ children?: ReactNode }>;
    const childChildren = el.props?.children;
    if (childChildren === undefined) return el;
    return cloneElement(el, undefined, transform(childChildren, name));
  }
  return node;
}

function swap(s: string, name: string): string {
  return s.replace(/\bHelix\b/g, name);
}
