import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/", label: "Panel", end: true },
  { to: "/stocks", label: "Hisseler" },
  { to: "/funds", label: "Fonlar" },
  { to: "/portfolio", label: "Portföy" },
  { to: "/analysis", label: "Analiz" },
  { to: "/backtest", label: "Backtest" },
  { to: "/settings", label: "Ayarlar" },
];

export function Layout() {
  const alerts = useQuery({
    queryKey: ["alerts", "unread-count"],
    queryFn: () => api.get<{ unread_count: number }>("/api/alerts?limit=1&unread_only=true"),
    refetchInterval: 60_000,
  });
  const unread = alerts.data?.unread_count ?? 0;

  return (
    <div className="min-h-full flex flex-col">
      <header className="border-b border-border bg-card/60 backdrop-blur sticky top-0 z-40">
        <div className="mx-auto max-w-6xl px-4 py-2.5 flex flex-wrap items-center gap-x-6 gap-y-2">
          <div className="font-semibold flex items-center gap-2">
            📊 Ekonomik Danışman
            <span className="text-[10px] uppercase tracking-wider rounded bg-secondary px-1.5 py-0.5 text-muted-foreground">
              yerel
            </span>
          </div>
          <nav className="flex flex-wrap gap-1 text-sm">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  cn(
                    "rounded-md px-3 py-1.5 transition-colors hover:bg-secondary",
                    isActive
                      ? "bg-accent text-accent-foreground font-medium"
                      : "text-muted-foreground",
                  )
                }
              >
                {n.label}
                {n.to === "/" && unread > 0 && (
                  <span className="ml-1.5 rounded-full bg-neg px-1.5 py-0.5 text-[10px] font-semibold text-white">
                    {unread}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Outlet />
      </main>

      <footer className="border-t border-border px-4 py-4 text-center text-xs text-muted-foreground">
        ⚠️ Bu uygulama <strong>yatırım tavsiyesi değildir</strong>. Yalnızca bilgilendirme
        amaçlıdır; tüm yatırım kararlarının sorumluluğu kullanıcıya aittir.{" "}
        <NavLink to="/disclaimer" className="underline">
          Tam metni oku
        </NavLink>
        .
      </footer>
    </div>
  );
}
