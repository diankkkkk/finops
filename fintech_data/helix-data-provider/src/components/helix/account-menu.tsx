"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Activity, Check, LogOut, ScrollText, UserCircle2, Users } from "lucide-react";
import { usePersona } from "@/components/helix/persona-context";
import { PERSONAS, personaInitials } from "@/lib/personas";

/**
 * Topbar account avatar — represents the current fake-subscriber persona.
 * Click to expand a dropdown showing the persona's profile + shortcuts
 * to *their* surfaces (My Licenses, My Activity, Sign out mock).
 *
 * Separate from <DemoSetupMenu> which is the presenter's gear icon.
 */
export function AccountMenu() {
  const { persona, setPersonaId } = usePersona();
  const [open, setOpen] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  // Tier pill colors against the dark royal-blue topbar.
  const tierCls =
    persona.tier === "Enterprise"
      ? "bg-violet-500/20 text-violet-100 border-violet-300/40"
      : persona.tier === "Standard"
        ? "bg-white/15 text-white border-white/30"
        : "bg-amber-400/20 text-amber-100 border-amber-300/40";

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={`Account: ${persona.firstName} ${persona.lastName}`}
        aria-haspopup="menu"
        aria-expanded={open}
        // Compound trigger: avatar + name + role + tier. The canonical
        // persona-identity surface in the app — visible regardless of dock
        // state. Hides text on narrower viewports to preserve the avatar.
        className="ml-1 inline-flex items-center gap-2 px-1 h-9 rounded-full hover:bg-white/10 transition-colors"
        title={`${persona.firstName} ${persona.lastName} · ${persona.role} · ${persona.org}`}
      >
        <span
          className="h-7 w-7 rounded-full text-white text-[11px] font-semibold inline-flex items-center justify-center shrink-0"
          style={{ background: persona.avatarColor }}
        >
          {personaInitials(persona)}
        </span>
        <span className="hidden lg:flex flex-col items-start min-w-0 max-w-[280px] leading-tight">
          <span className="flex items-center gap-1.5 min-w-0">
            <span className="text-[12.5px] font-semibold truncate">
              {persona.firstName} {persona.lastName}
            </span>
            <span
              className={`text-[9px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded-full border shrink-0 ${tierCls}`}
            >
              {persona.tier}
            </span>
          </span>
          <span className="block text-left text-[10.5px] text-white/70 truncate w-full">
            {persona.role}
          </span>
        </span>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full mt-2 w-72 bg-white border border-slate-200 rounded-md shadow-lg z-30 overflow-hidden text-slate-900"
        >
          <div className="p-4 border-b border-slate-100 flex items-start gap-3">
            <div
              className="h-10 w-10 rounded-full text-white text-[13px] font-semibold inline-flex items-center justify-center shrink-0"
              style={{ background: persona.avatarColor }}
            >
              {personaInitials(persona)}
            </div>
            <div className="min-w-0">
              <div className="text-[13.5px] font-semibold text-slate-900 truncate">
                {persona.firstName} {persona.lastName}
              </div>
              <div className="text-[11.5px] text-slate-500 truncate">
                {persona.role}
              </div>
              <div className="text-[11.5px] text-slate-700 mt-0.5 truncate">
                {persona.org}
              </div>
              <div className="mt-1.5 flex items-center gap-1.5 text-[10.5px]">
                <span
                  className={`px-1.5 py-[1px] rounded-full font-medium ${
                    persona.tier === "Enterprise"
                      ? "bg-violet-50 text-violet-700 border border-violet-200"
                      : persona.tier === "Standard"
                        ? "bg-blue-50 text-[color:var(--brand-topbar)] border border-blue-200"
                        : "bg-amber-50 text-amber-700 border border-amber-200"
                  }`}
                >
                  {persona.tier}
                </span>
                <span className="text-slate-500">·</span>
                <span className="text-slate-500 truncate">{persona.segment}</span>
                <span className="text-slate-500">·</span>
                <span className="text-slate-500">{persona.country}</span>
              </div>
            </div>
          </div>

          <ul className="py-1">
            <Item icon={UserCircle2} href="#" label="Profile" onClick={() => setOpen(false)} />
            <Item icon={ScrollText} href="/licenses" label="My Licenses" onClick={() => setOpen(false)} />
            <Item icon={Activity} href="/audit" label="My Activity" onClick={() => setOpen(false)} />
          </ul>

          {/* Persona switcher — lives under the avatar menu because that's
              where a user expects to "switch who they're viewing as." The
              Demo Setup gear handles brand / agents / setup, not identity. */}
          <div className="border-t border-slate-100">
            <button
              type="button"
              onClick={() => setSwitcherOpen((v) => !v)}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-[12.5px] text-slate-700 hover:bg-slate-50"
            >
              <Users className="h-3.5 w-3.5 text-slate-500" />
              <span className="flex-1 text-left">Switch persona</span>
              <span className="text-[10.5px] text-slate-400">{switcherOpen ? "Hide" : "Show"}</span>
            </button>
            {switcherOpen && (
              <ul className="px-2 pb-2 space-y-0.5">
                {PERSONAS.map((p) => {
                  const active = p.id === persona.id;
                  return (
                    <li key={p.id}>
                      <button
                        type="button"
                        onClick={() => {
                          setPersonaId(p.id);
                          setOpen(false);
                          setSwitcherOpen(false);
                        }}
                        role="menuitemradio"
                        aria-checked={active}
                        className={`w-full flex items-center gap-2.5 px-2 py-1.5 rounded text-left text-[12px] transition-colors ${
                          active ? "bg-blue-50" : "hover:bg-slate-50"
                        }`}
                      >
                        <span
                          className="h-7 w-7 rounded-full text-white text-[10.5px] font-semibold inline-flex items-center justify-center shrink-0"
                          style={{ background: p.avatarColor }}
                        >
                          {personaInitials(p)}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block font-medium text-slate-900 truncate">
                            {p.firstName} {p.lastName} <span className="text-[10.5px] text-slate-500 font-normal">· {p.role}</span>
                          </span>
                          <span className="block text-[10.5px] text-slate-500 truncate">
                            {p.org} · {p.tier} · {p.country}
                          </span>
                        </span>
                        {active && <Check className="h-3 w-3 text-[color:var(--brand-topbar)] shrink-0" />}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="border-t border-slate-100 py-1">
            <button
              type="button"
              onClick={() => setOpen(false)}
              role="menuitem"
              className="w-full flex items-center gap-2.5 px-3 py-2 text-[12.5px] text-red-600 hover:bg-red-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Item({
  icon: Icon,
  href,
  label,
  onClick,
}: {
  icon: typeof UserCircle2;
  href: string;
  label: string;
  onClick?: () => void;
}) {
  return (
    <li>
      <Link
        href={href}
        role="menuitem"
        onClick={onClick}
        className="flex items-center gap-2.5 px-3 py-2 text-[12.5px] text-slate-700 hover:bg-slate-50"
      >
        <Icon className="h-3.5 w-3.5 text-slate-500" />
        {label}
      </Link>
    </li>
  );
}
