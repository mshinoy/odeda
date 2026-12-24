import { Footprints, Settings } from "lucide-react";
import { Link, NavLink, Outlet, ScrollRestoration } from "react-router-dom";
import { useConfig } from "@/api/queries/useSettings";
import { useAutoSync } from "@/api/queries/useStatus";
import { syncAlert } from "@/features/settings/autoSyncSummary";
import { cn } from "@/lib/utils";

// Five: Today · Train (plan, race, load, Garmin, trends) · Activities · Map · Health.
const navItems = [
  { to: "/status", label: "Today" },
  { to: "/train", label: "Train" },
  { to: "/activities", label: "Activities" },
  { to: "/map", label: "Map" },
  { to: "/health", label: "Health" },
] as const;

function navLinkClass({ isActive }: { isActive: boolean }): string {
  return cn(
    "rounded-md px-3 py-1.5 text-sm whitespace-nowrap max-md:px-2 transition-colors",
    isActive
      ? "bg-primary text-primary-foreground"
      : "text-muted-foreground hover:bg-muted hover:text-foreground",
  );
}

/** Shown on a read-only demo instance, above every page, so nobody takes the data for real. */
export function DemoBanner() {
  const { data } = useConfig();
  if (!data?.demo) return null;
  return (
    <div
      role="note"
      className="bg-muted text-muted-foreground border-b px-8 py-1.5 text-center text-xs"
    >
      Demo with synthetic data. It is read-only, so nothing you click here changes anything.{" "}
      <Link to="/wrapped" className="text-foreground underline underline-offset-2">
        Make your own year video
      </Link>
      {" · "}
      <a
        href="https://github.com/mshinoy/odeda"
        className="text-foreground underline underline-offset-2"
        target="_blank"
        rel="noreferrer"
      >
        Get Odeda
      </a>
    </div>
  );
}

/** Above every page when the data has stopped updating and only the owner can fix it. */
export function SyncAlertBanner() {
  const { data } = useAutoSync();
  const alert = syncAlert(data);
  if (!alert) return null;
  return (
    <div
      role="alert"
      className="bg-destructive/10 text-foreground border-b px-[clamp(1.5rem,4vw,3rem)] py-2 text-center text-sm"
    >
      <span className="font-medium">{alert.title}.</span> {alert.detail}{" "}
      <Link to="/settings" className="underline underline-offset-2">
        Open Settings
      </Link>
    </div>
  );
}

export function AppShell() {
  // Here rather than on Settings: a run that lands while any page is open refreshes it.
  useAutoSync();
  // A public demo has no assistant: someone else would pay for its questions.
  const demo = useConfig().data?.demo ?? false;
  const items = demo ? navItems : [...navItems, { to: "/ask", label: "Ask" }];

  return (
    <div className="min-h-svh">
      <DemoBanner />
      <SyncAlertBanner />
      <header className="bg-background/85 sticky top-0 z-20 border-b backdrop-blur">
        <div className="mx-auto flex min-h-14 max-w-[1480px] flex-wrap items-center gap-x-3 px-[clamp(1.5rem,4vw,3rem)]">
          <Link
            to="/status"
            aria-label="Odeda, to Today"
            className="flex h-14 shrink-0 items-center gap-2"
          >
            <img src="/favicon.svg" alt="" className="size-8" />
            <span className="font-display hidden text-2xl font-black uppercase italic md:inline">
              Odeda
            </span>
          </Link>
          {/* On a phone the pages take a row of their own, so none of them is off the screen. */}
          <nav className="flex min-w-0 [scrollbar-width:none] items-center gap-1 overflow-x-auto max-md:order-last max-md:w-full max-md:pb-2">
            {items.map((item) => (
              <NavLink key={item.to} to={item.to} className={navLinkClass}>
                {item.label}
              </NavLink>
            ))}
          </nav>
          {/* Gear and Settings stay in the corner, out of the nav. */}
          <NavLink
            to="/gear"
            aria-label="Gear"
            className={(state) => cn(navLinkClass(state), "ml-auto px-2")}
          >
            <Footprints className="size-4" />
          </NavLink>
          <NavLink
            to="/settings"
            aria-label="Settings"
            className={(state) => cn(navLinkClass(state), "px-2")}
          >
            <Settings className="size-4" />
          </NavLink>
        </div>
      </header>
      <main className="short:py-3 mx-auto max-w-[1480px] px-[clamp(1.5rem,4vw,3rem)] py-6">
        <Outlet />
      </main>
      {/* A new page opens at the top; Back returns to where the list was scrolled. */}
      <ScrollRestoration />
    </div>
  );
}
