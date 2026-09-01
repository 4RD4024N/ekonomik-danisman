import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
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
  const location = useLocation();
  const navRef = useRef<HTMLElement>(null);
  const [indicator, setIndicator] = useState<{ left: number; width: number } | null>(null);
  const [themeSpin, setThemeSpin] = useState(false);

  const alerts = useQuery({
    queryKey: ["alerts", "unread-count"],
    queryFn: () => api.get<{ unread_count: number }>("/api/alerts?limit=1&unread_only=true"),
    refetchInterval: 60_000,
  });
  const unread = alerts.data?.unread_count ?? 0;

  // Aktif nav öğesinin altına kayan gösterge
  useLayoutEffect(() => {
    const el = navRef.current?.querySelector<HTMLElement>("[data-active='true']");
    if (el && navRef.current) {
      const navBox = navRef.current.getBoundingClientRect();
      const box = el.getBoundingClientRect();
      setIndicator({ left: box.left - navBox.left, width: box.width });
    }
  }, [location.pathname]);

  useEffect(() => {
    const onResize = () => {
      const el = navRef.current?.querySelector<HTMLElement>("[data-active='true']");
      if (el && navRef.current) {
        const navBox = navRef.current.getBoundingClientRect();
        const box = el.getBoundingClientRect();
        setIndicator({ left: box.left - navBox.left, width: box.width });
      }
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  return (
    <div className="min-h-full flex flex-col">
      <header className="sticky top-0 z-40 border-b border-border bg-background/70 backdrop-blur-xl supports-[backdrop-filter]:bg-background/60">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5">
          <div className="flex items-center gap-2 font-bold">
            <span className="grid h-7 w-7 place-items-center rounded-lg bg-primary/15 text-primary transition-transform hover:scale-110 hover:rotate-6">
              📊
            </span>
            <span className="hidden sm:inline">Ekonomik Danışman</span>
            <span className="rounded-md bg-secondary px-1.5 py-0.5 text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              yerel
            </span>
          </div>

          <nav ref={navRef} className="relative flex flex-1 flex-wrap gap-0.5 text-sm">
            {indicator && (
              <span
                className="nav-indicator absolute bottom-0 h-0.5 rounded-full bg-primary"
                style={{ left: indicator.left, width: indicator.width }}
              />
            )}
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  cn(
                    "relative rounded-lg px-3 py-1.5 font-medium transition-all duration-200",
                    isActive
                      ? "text-foreground"
                      : "text-muted-foreground hover:text-foreground hover:bg-secondary/60 hover:-translate-y-px",
                  )
                }
              >
                {({ isActive }) => (
                  <span data-active={isActive} className="inline-flex items-center">
                    {isActive && (
                      <span className="absolute inset-0 -z-10 rounded-lg bg-secondary animate-scale-in" />
                    )}
                    {n.label}
                    {n.to === "/" && unread > 0 && (
                      <span className="ml-1.5 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-neg px-1 text-2xs font-bold text-white tabular-nums animate-scale-in">
                        {unread}
                      </span>
                    )}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>

          <div className="flex items-center gap-1">
            <NavLink
              to="/"
              className="relative grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition-all hover:bg-secondary hover:text-foreground active:scale-90"
              title="Uyarılar"
            >
              <Bell className={cn("h-4 w-4", unread > 0 && "animate-[pulse-ring_2s_ease-in-out_infinite]")} />
              {unread > 0 && (
                <span className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full bg-neg animate-pulse" />
              )}
            </NavLink>
            <button
              onClick={() => {
                setThemeSpin(true);
                toggle();
                setTimeout(() => setThemeSpin(false), 400);
              }}
              className="grid h-8 w-8 place-items-center rounded-lg text-muted-foreground transition-all hover:bg-secondary hover:text-foreground active:scale-90"
              title={theme === "dark" ? "Açık temaya geç" : "Koyu temaya geç"}
            >
              <span className={cn("inline-flex transition-transform duration-500", themeSpin && "rotate-[360deg]")}>
                {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </span>
            </button>
          </div>
        </div>
      </header>

      <main key={location.pathname} className="page-enter mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-border px-4 py-5 text-center text-xs text-muted-foreground">
        ⚠️ Bu uygulama <strong className="font-semibold">yatırım tavsiyesi değildir</strong>. Yalnızca
        bilgilendirme amaçlıdır; tüm yatırım kararlarının sorumluluğu kullanıcıya aittir.{" "}
        <NavLink to="/disclaimer" className="text-primary underline underline-offset-2 hover:text-primary/80">
          Tam metni oku
        </NavLink>
      </footer>
    </div>
  );
}
