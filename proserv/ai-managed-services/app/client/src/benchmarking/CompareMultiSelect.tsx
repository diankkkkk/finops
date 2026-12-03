/**
 * "Compare with" multi-select — checkbox dropdown with two groups: Verticals
 * (practices) and Clients. Any mix can be selected; the benchmark becomes the
 * median over the union. Empty selection = whole portfolio.
 */
import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';

type Props = {
  verticals: string[];
  clients: { name: string; practice: string | null }[];
  selectedVerticals: string[];
  selectedClients: string[];
  onChange: (verticals: string[], clients: string[]) => void;
  summary: string;
};

export function CompareMultiSelect({
  verticals,
  clients,
  selectedVerticals,
  selectedClients,
  onChange,
  summary,
}: Props) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const toggle = (list: string[], v: string) =>
    list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
  const isAll = selectedVerticals.length === 0 && selectedClients.length === 0;
  const match = (s: string) => s.toLowerCase().includes(q.toLowerCase());
  // Ascending by vertical, then by client name within each vertical.
  const shownClients = clients
    .filter((c) => match(c.name) || match(c.practice ?? ''))
    .sort(
      (a, b) =>
        (a.practice ?? '￿').localeCompare(b.practice ?? '￿') ||
        a.name.localeCompare(b.name),
    );

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-2 rounded-lg border border-border bg-background px-3 py-1.5 text-sm font-medium min-w-[220px] justify-between"
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className="truncate max-w-[280px]">{isAll ? 'All clients (portfolio median)' : summary}</span>
        <ChevronDown className="size-4 text-muted-foreground shrink-0" />
      </button>

      {open && (
        <div className="absolute z-50 mt-1 w-[320px] rounded-xl border border-border bg-popover shadow-lg p-2">
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search clients or verticals…"
            className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-sm outline-none mb-2"
          />
          <Row label="All clients (portfolio median)" checked={isAll} onClick={() => onChange([], [])} />

          <div className="max-h-[340px] overflow-y-auto mt-1">
            <Group label="Verticals">
              {verticals.filter(match).map((v) => (
                <Row
                  key={v}
                  label={v}
                  hint={`${clients.filter((c) => c.practice === v).length} clients`}
                  checked={selectedVerticals.includes(v)}
                  onClick={() => onChange(toggle(selectedVerticals, v), selectedClients)}
                />
              ))}
            </Group>
            <Group label="Clients">
              {shownClients.map((c) => (
                <Row
                  key={c.name}
                  label={c.name}
                  hint={c.practice ?? undefined}
                  checked={selectedClients.includes(c.name)}
                  onClick={() => onChange(selectedVerticals, toggle(selectedClients, c.name))}
                />
              ))}
            </Group>
          </div>

          <div className="flex items-center justify-between border-t border-border mt-2 pt-2 px-1">
            <button
              type="button"
              onClick={() => onChange([], [])}
              className="text-xs text-muted-foreground hover:text-foreground"
            >
              Clear
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-xs font-semibold px-3 py-1 rounded-md bg-foreground text-background"
            >
              Done
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Group({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="mt-2">
      <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
        {label}
      </div>
      {children}
    </div>
  );
}

function Row({
  label,
  hint,
  checked,
  onClick,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="option"
      aria-selected={checked}
      onClick={onClick}
      className="w-full flex items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted"
    >
      <span
        className={`size-4 shrink-0 rounded border flex items-center justify-center ${checked ? 'bg-foreground border-foreground text-background' : 'border-border'}`}
      >
        {checked && <Check className="size-3" strokeWidth={3} />}
      </span>
      <span className="flex-1 truncate text-foreground">{label}</span>
      {hint && <span className="text-[11px] text-muted-foreground shrink-0">{hint}</span>}
    </button>
  );
}
