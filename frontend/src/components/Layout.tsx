import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Moon, Sun, Bell } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useTheme } from "@/lib/theme";

const NAV = [
  { to: "/", label: "Panel", end: true },
  { to: "/stocks", label: "Hisseler" },
  { to: "/funds", label: "Fonlar" },
  { to: "/portfolio", label: "Portföy" },
  { to: "/analysis", label: "Analiz" },
  { to: "/backtest", label: "Backtest" },
  { to: "/lab", label: "Lab" },
  { to: "/settings", label: "Ayarlar" },
];

export function Layout() {
  const { theme, toggle } = useTheme();
  const alerts = useQuery({
    queryKey: ["alerts", "unread-count"],
    queryFn: () => api.get<{ unread_count: number }>("/api/alerts?limit=1&unread_only=true"),
    refetchInterval: 60_000,
  });
  const unread = alerts.data?.unread_count ?? 0;

  return (
    <div className="min-h-full flex flex-col">
      <header className="sticky top-0 z-40 border-b border-border bg-background/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5">
          <div className="flex items-center gap-2 font-bold">
            <span className="grid h-7 w-7 place-items-center rounded-lg bg-primary/15 text-primary">
              📊
            </span>
            <span className="hidden sm:inline">Ekonomik Danışman</span>
            <span className="rounded-md bg-secondary px-1.5 py-0.5 text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              yerel
            </span>
          </div>

          <nav className="flex flex-1 flex-wrap gap-0.5 text-sm">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  cn(
                    "relative rounded-lg px-3 py-1.5 font-medium transition-colors",
                    isActive
                      ? "text-foreground"
                      : "text-muted-foreground hover:text-foreground hover:bg-secondary/60",
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <span className="absolute inset-0 -z-10 rounded-lg bg-secondary" />
                    )}
                    {n.label}
                    {n.to === "/" && unread > 0 && (
                      <span className="ml-1.5 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-neg px-1 text-2xs font-bold text-white tabular-nums">
                        {unread}
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            ))}
          </nav>

          <div className="flex items-center gap-1">
            <NavLink
              to="/"
              className="relative grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
              title="Uyarılar"
            >
              <Bell className="h-4 w-4" />
              {unread > 0 && (
                <span className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full bg-neg" />
              )}
            </NavLink>
            <button
              onClick={toggle}
              className="grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
              title={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-border px-4 py-5 text-center text-xs text-muted-foreground">
        ⚠️ Bu uygulama <strong className="font-semibold">yatırım tavsiyesi değildir</strong>. Yalnızca
        bilgilendirme amaçlıdır; tüm yatırım kararlarının sorumluluğu kullanıcıya aittir.{" "}
        <NavLink to="/disclaimer" className="text-primary underline underline-offset-2">
          Tam metni oku
        </NavLink>
      </footer>
    </div>
  );
}
