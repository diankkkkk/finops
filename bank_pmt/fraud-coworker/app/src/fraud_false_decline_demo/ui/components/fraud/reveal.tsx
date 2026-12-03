// "Show data sources": the one toggle that reveals the machinery under every rail row (G2c).
// Off, the screens are the working app with no product names. On, each row carries a coworker-ds
// XrayTag naming what produced it. XrayTag's own `xrayOn={false}` only hides with CSS, so the text
// would still be in the page; off here means the tag is not rendered at all. Every tag here is a
// live read, so XrayLegend is left out: its amber "calculated in-app" key would label nothing on
// screen and spend the one amber the design language allows per screen.
import type { XrayTagProps } from "@/components/shell";
import { ControlCluster, XrayTag } from "@/components/shell";
import type { ReactNode } from "react";
import { createContext, useContext, useState } from "react";
import { useAssets, useMe } from "@/lib/api";
import selector from "@/lib/selector";
import type { AssetRef } from "@/lib/assets";
import { assetHref } from "@/lib/assets";
import { InlineSlot } from "@/components/fraud/parts";

const RevealContext = createContext<{ on: boolean; toggle: () => void }>({ on: false, toggle: () => {} });

export function RevealProvider({ children }: { children: ReactNode }) {
  const [on, setOn] = useState(false);
  return <RevealContext.Provider value={{ on, toggle: () => setOn((v) => !v) }}>{children}</RevealContext.Provider>;
}

export function useReveal(): boolean {
  return useContext(RevealContext).on;
}

/** The single control. Lives in the top bar, so there is one affordance for the whole app. */
export function RevealToggle() {
  const { on, toggle } = useContext(RevealContext);
  // The top bar's grouped control (kit 1.2.0 .dc-ctrl-item), as disputes draws it. A solid button here would
  // read as a primary action; the toggle is a view setting.
  return (
    <ControlCluster
      items={[{
        node: (
          <button type="button" className="dc-ctrl-item" data-testid="reveal-toggle" aria-pressed={on ? "true" : "false"} onClick={toggle}>
            Show data sources
          </button>
        ),
      }]}
    />
  );
}

/** The link for a chip's asset: read from the served asset map only while the toggle is on, and only on live data.
 * Mock data reads a fixture, not the governed object, so its chips never link. */
function useServedHref(asset: AssetRef | undefined): string | undefined {
  const on = useReveal();
  const { data: me } = useMe(selector());
  const { data: served } = useAssets({ query: { enabled: on && asset !== undefined } });
  return asset && me?.data_mode === "live" ? assetHref(served?.data, asset) : undefined;
}

/** A provenance tag for one rail row, present only while the toggle is on. On mock data it never claims a
 * live read: it names the fixture and the governed object the same row reads in live mode. `asset` links the
 * chip to that real object in live mode (Gateway links_to_assets); with no served host the chip stays unlinked. */
export function Source({ asset, ...props }: XrayTagProps & { asset?: AssetRef }) {
  const on = useReveal();
  const { data, isError } = useMe(selector());
  const href = useServedHref(asset);
  if (!on) return null;
  // The identity did not answer: the tag says so, neutrally, and no skeleton waits on it.
  if (isError) {
    return (
      <span className="src-tag is-on src-tag--inline ffd-src-fixed" data-testid="source-unavailable">
        <span className="src-tag-link src-tag-link--nolink"><span className="src-tag-text">Source unavailable</span></span>
      </span>
    );
  }
  if (!data) return <InlineSlot width={150} label="Checking the data source" />;
  if (data?.data_mode !== "live") {
    const target = [props.source, props.object].filter(Boolean).join(" · ");
    return (
      // Same wrapper and chip markup as coworker-ds XrayTag (src-tag / src-tag-link), so it lays out as a chip;
      // a hollow mark instead of the live dot, and the text never says "live from".
      <span className="src-tag is-on src-tag--inline src-tag--live ffd-src-mock" data-testid="source-mock">
        <span className="src-tag-link src-tag-link--nolink">
          <span className="src-tag-mark" aria-hidden="true">&#9675;</span>
          <span className="src-tag-text">mock fixture; in live mode, read from <span className="src-tag-source">{target}</span></span>
        </span>
        {props.detail ? <span className="src-tag-detail" role="tooltip">{props.detail}</span> : null}
      </span>
    );
  }
  return <XrayTag inline mode="live" {...props} href={props.href ?? href} xrayOn />;
}

/** A chip for a figure that was not a live read, in either data mode: it never says "live from". */
function NotLiveTag({ testid, text, target, detail, asset }: { testid: string; text: string; target: string; detail: string; asset?: AssetRef }) {
  const on = useReveal();
  const href = useServedHref(asset);
  if (!on) return null;
  const inner = (
    <>
      <span className="src-tag-mark" aria-hidden="true">&#9675;</span>
      <span className="src-tag-text">{text} <span className="src-tag-source">{target}</span></span>
    </>
  );
  return (
    <span className="src-tag is-on src-tag--inline ffd-src-fixed" data-testid={testid}>
      {href
        ? <a className="src-tag-link" href={href} target="_blank" rel="noopener noreferrer">{inner}</a>
        : <span className="src-tag-link src-tag-link--nolink">{inner}</span>}
      <span className="src-tag-detail" role="tooltip">{detail}</span>
    </span>
  );
}

/** Features a replayed authorization was scored on: the replay's own record, not a Lakebase read at swipe time. */
export function ReplaySource({ object, detail, text = "Features from the replay," }: { object: string; detail: string; text?: string }) {
  return <NotLiveTag testid="source-replay" text={text} target={object} detail={detail} />;
}

/** A stored or offline record read from Unity Catalog: named as what it is (GAPS 2026-10-26 P1-8), never as "live from". */
export function RecordSource({ text, object, detail, asset }: { text: string; object: string; detail: string; asset?: AssetRef }) {
  return <NotLiveTag testid="source-record" text={`${text}, from Unity Catalog`} target={object} detail={detail} asset={asset} />;
}

/** A figure from outside this demo's data, with its citation. No table is read for it. */
export function ExternalSource({ citation, detail }: { citation: string; detail: string }) {
  return <NotLiveTag testid="source-external" text="External figure, cited from" target={citation} detail={detail} />;
}

/** Visible only while ``on``: anything else that is machinery, not the working app (timings, hashes). */
export function Revealed({ children }: { children: ReactNode }) {
  return useReveal() ? <>{children}</> : null;
}
