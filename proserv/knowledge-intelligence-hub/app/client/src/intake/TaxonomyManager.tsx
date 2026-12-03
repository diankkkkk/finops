/**
 * Taxonomy Manager — the Manage & Measure admin surface (first tab) for the firm's three-axis
 * knowledge taxonomy: Practices (practice → sub-practice), Industries (flat),
 * Geographies (flat), and a Coverage matrix (which Practice × Industry
 * combinations are active per geography).
 *
 * Every add / rename / delete / reorder / toggle hits a real endpoint and
 * persists to Lakebase; the server returns the full taxonomy, which replaces
 * local state — so a refresh shows exactly what the session left. No browser
 * prompt()/confirm(): add/rename use an inline modal, delete uses a confirm
 * modal. Styled with the shared library theme.
 */
import { useCallback, useEffect, useState } from 'react';
import {
  ChevronRight,
  Pencil,
  Trash2,
  Plus,
  ArrowUp,
  ArrowDown,
  X,
  Loader2,
  Tags,
} from 'lucide-react';
import {
  fetchTaxonomyManager,
  addPractice,
  renamePractice,
  deletePractice,
  addSub,
  renameSub,
  deleteSub,
  addSubIndustry,
  renameSubIndustry,
  deleteSubIndustry,
  addFlat,
  renameFlat,
  deleteFlat,
  reorderFlat,
  toggleCoverage,
  type FullTaxonomy,
  type TaxPractice,
  type FlatAxis,
} from '@/lib/returns';
import { fetchClassifyStatus, startClassify, type ClassifyState } from '@/lib/returns';
import { PAL, SERIF, hairline } from '@/shared/libraryTheme';

type Tab = 'practices' | 'industries' | 'geographies' | 'matrix';
type PromptState = { title: string; initial: string; placeholder: string; onSubmit: (v: string) => void } | null;
type ConfirmState = { title: string; message: string; onConfirm: () => void } | null;

const cardStyle: React.CSSProperties = { background: PAL.surface, border: hairline, borderRadius: 12 };

export function TaxonomyManager() {
  const [data, setData] = useState<FullTaxonomy | null>(null);
  const [tab, setTab] = useState<Tab>('practices');
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [geoId, setGeoId] = useState<string>('');
  const [prompt, setPrompt] = useState<PromptState>(null);
  const [confirm, setConfirm] = useState<ConfirmState>(null);

  const load = useCallback(() => {
    void fetchTaxonomyManager().then(setData).catch(() => {});
  }, []);
  useEffect(load, [load]);

  // Keep the matrix geography selection valid as geographies change.
  useEffect(() => {
    if (!data) return;
    if (!data.geographies.some((g) => g.id === geoId)) {
      setGeoId(data.geographies[0]?.id ?? '');
    }
  }, [data, geoId]);

  // Run a mutation that returns the full taxonomy; replace state with the result.
  const run = useCallback((p: Promise<FullTaxonomy>) => {
    void p.then(setData).catch(() => {});
  }, []);

  if (!data) {
    return (
      <div className="flex items-center gap-2 justify-center py-16 text-sm" style={{ color: PAL.muted }}>
        <Loader2 className="size-4 animate-spin" /> Loading taxonomy…
      </div>
    );
  }

  const coverageOff = new Set(data.coverageOff.map((c) => `${c.geographyId}|${c.practiceId}|${c.industryId}`));
  const cellOn = (g: string, p: string, i: string) => !coverageOff.has(`${g}|${p}|${i}`);

  // Shared renderer for a hierarchical axis (Practices and Industries both use
  // this: top-level groups, each expandable to manage its sub-items).
  type HierApi = {
    addGroup: (name: string) => Promise<FullTaxonomy>;
    renameGroup: (id: string, name: string) => Promise<FullTaxonomy>;
    deleteGroup: (id: string) => Promise<FullTaxonomy>;
    addSub: (groupId: string, name: string) => Promise<FullTaxonomy>;
    renameSub: (id: string, name: string) => Promise<FullTaxonomy>;
    deleteSub: (id: string) => Promise<FullTaxonomy>;
  };
  const renderHierarchy = (cfg: {
    title: string;
    groupNoun: string; // 'practice' | 'industry'
    subNoun: string; // 'sub-practice' | 'sub-industry'
    axisKey: 'practices' | 'industries';
    items: TaxPractice[];
    api: HierApi;
  }) => {
    const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
    return (
      <div className="space-y-3">
        <AxisHead
          title={cfg.title}
          desc={`Top-level ${cfg.title.toLowerCase()}, each with ${cfg.subNoun}s. Expand a group to manage them.`}
          addLabel={`Add ${cfg.groupNoun}`}
          onAdd={() =>
            setPrompt({
              title: `New ${cfg.groupNoun}`,
              initial: '',
              placeholder: `${cap(cfg.groupNoun)} name`,
              onSubmit: (v) =>
                run(
                  cfg.api.addGroup(v).then((d) => {
                    const added = [...d[cfg.axisKey]].sort((a, b) => a.sortOrder - b.sortOrder).at(-1);
                    if (added) setOpen((o) => ({ ...o, [added.id]: true }));
                    return d;
                  }),
                ),
            })
          }
        />
        <div className="space-y-2.5">
          {cfg.items.map((p) => {
            const isOpen = !!open[p.id];
            return (
              <div key={p.id} className="overflow-hidden" style={cardStyle}>
                <div className="flex items-center gap-2.5 px-3.5 py-3">
                  <button
                    onClick={() => setOpen((o) => ({ ...o, [p.id]: !isOpen }))}
                    className="shrink-0"
                    aria-label={isOpen ? 'Collapse' : 'Expand'}
                  >
                    <ChevronRight
                      className="size-4 transition-transform"
                      style={{ color: PAL.muted, transform: isOpen ? 'rotate(90deg)' : 'none' }}
                    />
                  </button>
                  <span className="flex-1 text-sm font-semibold" style={{ color: PAL.navy }}>
                    {p.name}
                  </span>
                  <span
                    className="text-[11px] font-semibold rounded-full px-2 py-0.5"
                    style={{ background: PAL.track, color: PAL.muted }}
                  >
                    {p.subs.length} {cfg.subNoun}s
                  </span>
                  <IconBtn
                    title={`Rename ${cfg.groupNoun}`}
                    onClick={() =>
                      setPrompt({
                        title: `Rename ${cfg.groupNoun}`,
                        initial: p.name,
                        placeholder: `${cap(cfg.groupNoun)} name`,
                        onSubmit: (v) => run(cfg.api.renameGroup(p.id, v)),
                      })
                    }
                  >
                    <Pencil className="size-3.5" />
                  </IconBtn>
                  <IconBtn
                    danger
                    title={`Delete ${cfg.groupNoun}`}
                    onClick={() =>
                      setConfirm({
                        title: `Delete “${p.name}”?`,
                        message: `This removes the ${cfg.groupNoun}, all its ${cfg.subNoun}s, and its coverage-matrix entries. Assets already tagged keep their text label.`,
                        onConfirm: () => run(cfg.api.deleteGroup(p.id)),
                      })
                    }
                  >
                    <Trash2 className="size-3.5" />
                  </IconBtn>
                </div>
                {isOpen && (
                  <div className="px-4 pb-3.5 pl-11" style={{ borderTop: hairline }}>
                    {p.subs.map((s) => (
                      <div
                        key={s.id}
                        className="flex items-center gap-2.5 py-2 text-[13px]"
                        style={{ borderBottom: `1px dashed ${PAL.border}` }}
                      >
                        <span className="flex-1" style={{ color: PAL.muted }}>
                          {s.name}
                        </span>
                        <IconBtn
                          title={`Rename ${cfg.subNoun}`}
                          onClick={() =>
                            setPrompt({
                              title: `Rename ${cfg.subNoun}`,
                              initial: s.name,
                              placeholder: `${cap(cfg.subNoun)} name`,
                              onSubmit: (v) => run(cfg.api.renameSub(s.id, v)),
                            })
                          }
                        >
                          <Pencil className="size-3" />
                        </IconBtn>
                        <IconBtn
                          danger
                          title={`Delete ${cfg.subNoun}`}
                          onClick={() =>
                            setConfirm({
                              title: `Delete “${s.name}”?`,
                              message: `This removes the ${cfg.subNoun} from the taxonomy.`,
                              onConfirm: () => run(cfg.api.deleteSub(s.id)),
                            })
                          }
                        >
                          <X className="size-3" />
                        </IconBtn>
                      </div>
                    ))}
                    <button
                      onClick={() =>
                        setPrompt({
                          title: `New ${cfg.subNoun}`,
                          initial: '',
                          placeholder: `${cap(cfg.subNoun)} name`,
                          onSubmit: (v) => run(cfg.api.addSub(p.id, v)),
                        })
                      }
                      className="mt-2.5 w-full text-left text-[12px] font-semibold px-3 py-2 rounded-lg transition-colors"
                      style={{ border: `1px dashed ${PAL.border}`, color: PAL.amber }}
                    >
                      + Add {cfg.subNoun}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-5">
      {/* Heading */}
      <div className="flex items-center gap-2">
        <Tags className="size-4" style={{ color: PAL.amber }} />
        <span className="text-base font-semibold" style={{ fontFamily: SERIF, color: PAL.navy }}>
          Taxonomy Manager
        </span>
        <span className="text-xs" style={{ color: PAL.muted }}>
          · edit the Practice, Industry &amp; Geography axes — and which combinations are active
        </span>
        <div className="flex-1" />
        <AiTagging />
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 flex-wrap" style={{ borderBottom: hairline }}>
        <TabBtn active={tab === 'practices'} onClick={() => setTab('practices')}>
          Practices <Count n={data.practices.length} />
        </TabBtn>
        <TabBtn active={tab === 'industries'} onClick={() => setTab('industries')}>
          Industries <Count n={data.industries.length} />
        </TabBtn>
        <TabBtn active={tab === 'geographies'} onClick={() => setTab('geographies')}>
          Geographies <Count n={data.geographies.length} />
        </TabBtn>
        <TabBtn active={tab === 'matrix'} onClick={() => setTab('matrix')}>
          Coverage Matrix
        </TabBtn>
      </div>

      {/* Practices (hierarchical) */}
      {tab === 'practices' &&
        renderHierarchy({
          title: 'Practices',
          groupNoun: 'practice',
          subNoun: 'sub-practice',
          axisKey: 'practices',
          items: data.practices,
          api: {
            addGroup: addPractice,
            renameGroup: renamePractice,
            deleteGroup: deletePractice,
            addSub,
            renameSub,
            deleteSub,
          },
        })}

      {/* Industries (hierarchical — same pattern as Practices) */}
      {tab === 'industries' &&
        renderHierarchy({
          title: 'Industries',
          groupNoun: 'industry',
          subNoun: 'sub-industry',
          axisKey: 'industries',
          items: data.industries,
          api: {
            addGroup: (n) => addFlat('industries', n),
            renameGroup: (id, n) => renameFlat('industries', id, n),
            deleteGroup: (id) => deleteFlat('industries', id),
            addSub: addSubIndustry,
            renameSub: renameSubIndustry,
            deleteSub: deleteSubIndustry,
          },
        })}

      {/* Geographies (flat, reorderable) */}
      {tab === 'geographies' && (
        <FlatAxisPanel
          axis="geographies"
          items={data.geographies}
          onAdd={(label) =>
            setPrompt({
              title: `New ${label}`,
              initial: '',
              placeholder: `${label} name`,
              onSubmit: (v) => run(addFlat('geographies', v)),
            })
          }
          onRename={(id, cur, label) =>
            setPrompt({
              title: `Rename ${label}`,
              initial: cur,
              placeholder: `${label} name`,
              onSubmit: (v) => run(renameFlat('geographies', id, v)),
            })
          }
          onDelete={(id, cur) =>
            setConfirm({
              title: `Delete “${cur}”?`,
              message: 'This removes it from the taxonomy and clears its coverage-matrix entries.',
              onConfirm: () => run(deleteFlat('geographies', id)),
            })
          }
          onReorder={(ids) => run(reorderFlat('geographies', ids))}
        />
      )}

      {/* Coverage matrix */}
      {tab === 'matrix' && (
        <div className="space-y-3">
          <AxisHead
            title="Coverage Matrix"
            desc="Toggle which Practice × Industry combinations are active for a geography. Turning a cell off hides that combination from filters and tagging in that region — it doesn't delete any assets."
          />
          <div className="flex items-center gap-4 flex-wrap">
            <label
              className="inline-flex items-center gap-2 text-[13px] px-3 py-2"
              style={{ ...cardStyle, borderRadius: 10 }}
            >
              <span className="font-semibold" style={{ color: PAL.muted }}>
                Geography
              </span>
              <select
                value={geoId}
                onChange={(e) => setGeoId(e.target.value)}
                className="outline-none font-semibold bg-transparent"
                style={{ color: PAL.navy }}
              >
                {data.geographies.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex items-center gap-4 text-[12px] ml-auto" style={{ color: PAL.muted }}>
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-sm" style={{ background: PAL.sage }} /> Active
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-sm" style={{ background: PAL.border }} /> Inactive
              </span>
            </div>
          </div>

          <div className="overflow-x-auto" style={{ ...cardStyle, borderRadius: 14 }}>
            <table style={{ borderCollapse: 'collapse', width: '100%', fontSize: 12.5 }}>
              <thead>
                <tr>
                  <th
                    style={{
                      position: 'sticky',
                      left: 0,
                      zIndex: 3,
                      background: PAL.surface,
                      borderBottom: hairline,
                      borderRight: hairline,
                    }}
                  />
                  {data.industries.map((ind) => (
                    <th
                      key={ind.id}
                      style={{
                        background: PAL.surface,
                        padding: '10px 8px',
                        fontWeight: 700,
                        color: PAL.muted,
                        minWidth: 92,
                        maxWidth: 92,
                        height: 128,
                        writingMode: 'vertical-rl',
                        transform: 'rotate(180deg)',
                        textAlign: 'left',
                        borderBottom: hairline,
                        borderRight: hairline,
                      }}
                    >
                      {ind.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.practices.map((p) => (
                  <tr key={p.id}>
                    <td
                      style={{
                        position: 'sticky',
                        left: 0,
                        zIndex: 2,
                        background: PAL.surface,
                        padding: '10px 14px',
                        fontWeight: 700,
                        whiteSpace: 'nowrap',
                        color: PAL.navy,
                        borderBottom: hairline,
                        borderRight: hairline,
                      }}
                    >
                      {p.name}
                    </td>
                    {data.industries.map((ind) => {
                      const on = cellOn(geoId, p.id, ind.id);
                      return (
                        <td key={ind.id} style={{ padding: 0, borderBottom: hairline, borderRight: hairline, textAlign: 'center' }}>
                          <button
                            onClick={() => run(toggleCoverage(geoId, p.id, ind.id))}
                            title={`${p.name} × ${ind.name} — ${on ? 'active' : 'inactive'} (click to toggle)`}
                            style={{
                              width: '100%',
                              height: 44,
                              border: 'none',
                              fontWeight: 700,
                              fontSize: 13,
                              cursor: 'pointer',
                              background: on ? 'color-mix(in srgb, #5B7A6D 16%, transparent)' : PAL.paper,
                              color: on ? PAL.sage : PAL.border,
                            }}
                          >
                            {on ? '●' : '—'}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-[12px]" style={{ color: PAL.muted }}>
            Showing top-level practices only. Sub-practice-level overrides can be added the same way if a region needs finer control.
          </p>
        </div>
      )}

      {prompt && (
        <PromptModal
          title={prompt.title}
          initial={prompt.initial}
          placeholder={prompt.placeholder}
          onSubmit={(v) => {
            prompt.onSubmit(v);
            setPrompt(null);
          }}
          onClose={() => setPrompt(null)}
        />
      )}
      {confirm && (
        <ConfirmModal
          title={confirm.title}
          message={confirm.message}
          onConfirm={() => {
            confirm.onConfirm();
            setConfirm(null);
          }}
          onClose={() => setConfirm(null)}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
function FlatAxisPanel({
  axis,
  items,
  onAdd,
  onRename,
  onDelete,
  onReorder,
}: {
  axis: FlatAxis;
  items: { id: string; name: string }[];
  onAdd: (label: string) => void;
  onRename: (id: string, cur: string, label: string) => void;
  onDelete: (id: string, cur: string) => void;
  onReorder: (ids: string[]) => void;
}) {
  const label = axis === 'industries' ? 'industry' : 'geography';
  const title = axis === 'industries' ? 'Industries' : 'Geographies';
  const desc =
    axis === 'industries'
      ? 'Client verticals. Flat list — reorder with the arrows to control display order elsewhere in the app.'
      : 'Delivery regions. Flat list, same editing pattern as Industries.';
  const move = (idx: number, dir: -1 | 1) => {
    const j = idx + dir;
    if (j < 0 || j >= items.length) return;
    const ids = items.map((x) => x.id);
    [ids[idx], ids[j]] = [ids[j], ids[idx]];
    onReorder(ids);
  };
  return (
    <div className="space-y-3">
      <AxisHead title={title} desc={desc} addLabel={`Add ${label}`} onAdd={() => onAdd(label)} />
      <div className="space-y-2">
        {items.map((it, idx) => (
          <div key={it.id} className="flex items-center gap-2.5 px-4 py-3" style={cardStyle}>
            <IconBtn title="Move up" disabled={idx === 0} onClick={() => move(idx, -1)}>
              <ArrowUp className="size-3.5" />
            </IconBtn>
            <IconBtn title="Move down" disabled={idx === items.length - 1} onClick={() => move(idx, 1)}>
              <ArrowDown className="size-3.5" />
            </IconBtn>
            <span className="flex-1 text-[14px] font-semibold" style={{ color: PAL.navy }}>
              {it.name}
            </span>
            <IconBtn title={`Rename ${label}`} onClick={() => onRename(it.id, it.name, label)}>
              <Pencil className="size-3.5" />
            </IconBtn>
            <IconBtn danger title={`Delete ${label}`} onClick={() => onDelete(it.id, it.name)}>
              <Trash2 className="size-3.5" />
            </IconBtn>
          </div>
        ))}
      </div>
    </div>
  );
}

function AxisHead({
  title,
  desc,
  addLabel,
  onAdd,
}: {
  title: string;
  desc: string;
  addLabel?: string;
  onAdd?: () => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <h3 className="text-[15px] font-semibold" style={{ fontFamily: SERIF, color: PAL.navy }}>
          {title}
        </h3>
        <p className="text-[13px] mt-1 max-w-xl" style={{ color: PAL.muted }}>
          {desc}
        </p>
      </div>
      {addLabel && onAdd && (
        <button
          onClick={onAdd}
          className="shrink-0 inline-flex items-center gap-1.5 px-4 py-2.5 text-[13px] font-semibold rounded-lg transition-opacity hover:opacity-90"
          style={{ background: PAL.navy, color: '#FFFFFF' }}
        >
          <Plus className="size-4" /> {addLabel}
        </button>
      )}
    </div>
  );
}

function TabBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className="relative px-4 pb-3 text-sm font-bold transition-colors"
      style={{ color: active ? PAL.navy : PAL.muted }}
    >
      <span className="inline-flex items-center gap-1">{children}</span>
      {active && <span className="absolute left-0 right-0 -bottom-px h-0.5" style={{ background: PAL.amber }} />}
    </button>
  );
}

function Count({ n }: { n: number }) {
  return (
    <span className="text-[12px] font-semibold" style={{ color: PAL.muted }}>
      ({n})
    </span>
  );
}

function IconBtn({
  children,
  onClick,
  title,
  danger,
  disabled,
}: {
  children: React.ReactNode;
  onClick: () => void;
  title: string;
  danger?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={title}
      aria-label={title}
      className="inline-flex items-center justify-center rounded-lg transition-colors disabled:opacity-30"
      style={{
        width: 30,
        height: 30,
        border: hairline,
        color: danger ? '#B33A3A' : PAL.muted,
        background: PAL.surface,
      }}
    >
      {children}
    </button>
  );
}

// ---------------------------------------------------------------------------
function ModalShell({ children, onClose }: { children: React.ReactNode; onClose: () => void }) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(26,43,76,0.35)' }}
      onClick={onClose}
    >
      <div
        className="w-full max-w-md"
        style={{ background: PAL.paper, border: hairline, borderRadius: 16 }}
        onClick={(e) => e.stopPropagation()}
      >
        {children}
      </div>
    </div>
  );
}

function PromptModal({
  title,
  initial,
  placeholder,
  onSubmit,
  onClose,
}: {
  title: string;
  initial: string;
  placeholder: string;
  onSubmit: (v: string) => void;
  onClose: () => void;
}) {
  const [value, setValue] = useState(initial);
  const submit = () => {
    const v = value.trim();
    if (v) onSubmit(v);
  };
  return (
    <ModalShell onClose={onClose}>
      <div className="p-5 space-y-4">
        <div className="text-base font-semibold" style={{ fontFamily: SERIF, color: PAL.navy }}>
          {title}
        </div>
        <input
          autoFocus
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') submit();
            if (e.key === 'Escape') onClose();
          }}
          placeholder={placeholder}
          className="w-full px-3 py-2.5 text-sm outline-none"
          style={{ background: PAL.surface, border: hairline, borderRadius: 10, color: PAL.navy }}
        />
        <div className="flex items-center justify-end gap-2">
          <button
            onClick={onClose}
            className="px-3 py-2 text-sm font-medium rounded-lg"
            style={{ background: PAL.surface, border: hairline, color: PAL.navy }}
          >
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={!value.trim()}
            className="px-4 py-2 text-sm font-semibold rounded-lg disabled:opacity-50 hover:opacity-90 transition-opacity"
            style={{ background: PAL.amber, color: '#FFFFFF' }}
          >
            Save
          </button>
        </div>
      </div>
    </ModalShell>
  );
}

function ConfirmModal({
  title,
  message,
  onConfirm,
  onClose,
}: {
  title: string;
  message: string;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <ModalShell onClose={onClose}>
      <div className="p-5 space-y-4">
        <div className="text-base font-semibold" style={{ fontFamily: SERIF, color: PAL.navy }}>
          {title}
        </div>
        <p className="text-sm" style={{ color: PAL.muted }}>
          {message}
        </p>
        <div className="flex items-center justify-end gap-2">
          <button
            onClick={onClose}
            className="px-3 py-2 text-sm font-medium rounded-lg"
            style={{ background: PAL.surface, border: hairline, color: PAL.navy }}
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="px-4 py-2 text-sm font-semibold rounded-lg text-white hover:opacity-90 transition-opacity"
            style={{ background: '#B33A3A' }}
          >
            Delete
          </button>
        </div>
      </div>
    </ModalShell>
  );
}

// AI tagging — every document is classified against THIS taxonomy with the
// ai_classify AI Function. After an edit, tags are stale until re-classified.
function AiTagging() {
  const [st, setSt] = useState<ClassifyState | null>(null);
  const load = useCallback(() => {
    void fetchClassifyStatus().then(setSt).catch(() => {});
  }, []);
  useEffect(load, [load]);
  useEffect(() => {
    if (st?.state !== 'running') return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [st?.state, load]);
  const cov = st?.coverage;
  const running = st?.state === 'running';
  const needs = (cov?.assets ?? 0) - (cov?.tagged ?? 0);
  return (
    <div className="flex items-center gap-3 text-xs" style={{ color: PAL.muted }}>
      <span>
        {running
          ? `AI classifying… ${st!.done.toLocaleString()} of ${st!.total.toLocaleString()}`
          : cov
            ? needs > 0
              ? `${cov.tagged.toLocaleString()} of ${cov.assets.toLocaleString()} documents tagged · ${needs.toLocaleString()} need classifying`
              : `All ${cov.assets.toLocaleString()} documents tagged with ai_classify`
            : ''}
        {st?.state === 'failed' && st.error ? ` · last run failed: ${st.error}` : ''}
      </span>
      <button
        disabled={running}
        onClick={() => void startClassify(needs === 0).then(() => setTimeout(load, 500)).catch(() => {})}
        className="px-2.5 py-1 font-semibold"
        style={{ border: hairline, borderRadius: 999, color: PAL.navy, background: PAL.surface, opacity: running ? 0.5 : 1 }}
        title="Classify every document against the current taxonomy with the ai_classify AI Function"
      >
        {needs > 0 ? 'Classify with AI' : 'Re-classify all with AI'}
      </button>
    </div>
  );
}
