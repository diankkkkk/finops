import { NavLink } from 'react-router';
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from '@databricks/appkit-ui/react';
import {
  Building2,
  Layers,
  LayoutGrid,
  Scale,
  ScrollText,
  Search,
  Settings,
} from 'lucide-react';
import { useSession } from '@/lib/api';
import { usePersona } from '@/lib/persona';

const DM_NAV = [
  { to: '/', label: 'Briefing', icon: LayoutGrid, end: true },
  { to: '/clients', label: 'Clients', icon: Building2, end: false },
  { to: '/benchmarking', label: 'Client Benchmarking', icon: Scale, end: false },
  { to: '/investigations', label: 'Investigations', icon: Search, end: false },
];

const VP_NAV = [
  { to: '/vp', label: 'Executive Briefing', icon: LayoutGrid, end: true },
  { to: '/vp/practices', label: 'Practices & Verticals', icon: Layers, end: false },
  { to: '/vp/qbr', label: 'Board & QBR Narratives', icon: ScrollText, end: false },
];

export function AppSidebar() {
  const { config } = useSession();
  const { persona } = usePersona();
  const navItems = persona === 'vp' ? VP_NAV : DM_NAV;
  const appTitle =
    persona === 'vp'
      ? 'Practice Portfolio Intelligence'
      : (config?.branding.appName ?? 'Service Delivery Intelligence');
  const { isMobile, setOpenMobile } = useSidebar();

  // On phone the sidebar opens as a full-height overlay; collapse it after
  // any nav so the user lands on the destination, not a covered screen.
  const closeOnMobile = () => {
    if (isMobile) setOpenMobile(false);
  };

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <NavLink to={persona === 'vp' ? '/vp' : '/'} onClick={closeOnMobile} className="flex items-center gap-2.5 px-2 py-2 rounded-md hover:bg-sidebar-accent transition-colors">
          <div
            className="flex aspect-square size-8 items-center justify-center rounded-md text-primary-foreground font-semibold shrink-0"
            style={{ background: 'var(--primary)' }}
          >
            {appTitle[0]?.toUpperCase() ?? '•'}
          </div>
          <div className="flex flex-col leading-tight overflow-hidden group-data-[collapsible=icon]:hidden">
            <span className="text-sm font-semibold truncate">{appTitle}</span>
          </div>
        </NavLink>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu>
              {navItems.map((item) => (
                <SidebarMenuItem key={item.to}>
                  <NavLink to={item.to} end={item.end} onClick={closeOnMobile}>
                    {({ isActive }) => (
                      <SidebarMenuButton isActive={isActive} tooltip={item.label}>
                        <item.icon className="size-4" />
                        <span>{item.label}</span>
                      </SidebarMenuButton>
                    )}
                  </NavLink>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        {/* Admin — demo-operator tools (reset, traces, how it works). */}
        <SidebarGroup className="mt-auto">
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <NavLink to="/admin" onClick={closeOnMobile}>
                  {({ isActive }) => (
                    <SidebarMenuButton isActive={isActive} tooltip="Admin">
                      <Settings className="size-4" />
                      <span>Admin</span>
                    </SidebarMenuButton>
                  )}
                </NavLink>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        {/* Governance footer — the "all of this is governed" beat. */}
        <SidebarGroup className="group-data-[collapsible=icon]:hidden">
          <SidebarGroupContent className="px-3 py-2">
            <div className="text-[9px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
              Governed by
            </div>
            <div className="text-xs font-semibold text-foreground mt-0.5">
              Unity Catalog
            </div>
            <div className="text-[11px] text-muted-foreground leading-snug mt-0.5">
              7 client catalogs · 1 shared portfolio schema
            </div>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  );
}
