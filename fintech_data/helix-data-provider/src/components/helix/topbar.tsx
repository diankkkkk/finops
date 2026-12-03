"use client";

import Link from "next/link";
import { HelpCircle } from "lucide-react";
import { Wordmark } from "@/components/brand/wordmark";
import { AccountMenu } from "@/components/helix/account-menu";
import { DemoSetupMenu } from "@/components/helix/demo-setup-menu";
import { MobileNav } from "@/components/helix/mobile-nav";
import { MobileSearch } from "@/components/helix/mobile-search";
import { NotificationsButton } from "@/components/helix/notifications-button";
import { TopbarSearch } from "@/components/helix/topbar-search";

export function HelixTopbar() {
  return (
    <header
      className="h-14 shrink-0 px-4 grid grid-cols-[1fr_auto_1fr] items-center text-white"
      style={{ background: "var(--brand-topbar)" }}
    >
      {/* Left — hamburger (mobile) + wordmark */}
      <div className="flex items-center gap-1.5">
        <MobileNav />
        <Link href="/" className="flex items-center hover:opacity-90 transition-opacity">
          <Wordmark tone="dark" size={26} />
        </Link>
      </div>

      {/* Center — universal search. Desktop only: its min-w would blow out the
          mobile topbar, and a mobile search overlay is a later increment. */}
      <div className="hidden md:block">
        <TopbarSearch />
      </div>

      {/* Right — utility icons + Demo Setup gear + Account avatar */}
      <div className="flex items-center justify-end gap-1">
        <MobileSearch />
        <NotificationsButton />
        <button
          aria-label="Help"
          className="hidden sm:inline-flex h-9 w-9 items-center justify-center rounded-full hover:bg-white/10 transition-colors"
        >
          <HelpCircle className="h-5 w-5" />
        </button>
        <DemoSetupMenu />
        <AccountMenu />
      </div>
    </header>
  );
}
