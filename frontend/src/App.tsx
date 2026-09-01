import { Routes, Route, Navigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Layout } from "@/components/Layout";
import { DashboardPage } from "@/pages/DashboardPage";
import { StocksPage } from "@/pages/StocksPage";
import { StockDetailPage } from "@/pages/StockDetailPage";
import { FundsPage } from "@/pages/FundsPage";
import { FundDetailPage } from "@/pages/FundDetailPage";
import { PortfolioPage } from "@/pages/PortfolioPage";
import { AnalysisPage } from "@/pages/AnalysisPage";
import { BacktestPage } from "@/pages/BacktestPage";
import { LabPage } from "@/pages/LabPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { DisclaimerPage } from "@/pages/DisclaimerPage";

interface Health {
  status: string;
  disclaimer_accepted: boolean;
}

export default function App() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api.get<Health>("/health"),
  });

  if (health.isLoading) {
    return (
      <div className="flex h-full items-center justify-center text-muted-foreground">Yükleniyor…</div>
    );
  }

  const accepted = health.data?.disclaimer_accepted ?? false;

  if (!accepted) {
    return (
      <Routes>
        <Route path="/disclaimer" element={<DisclaimerPage />} />
        <Route path="*" element={<Navigate to="/disclaimer" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/disclaimer" element={<DisclaimerPage />} />
      <Route element={<Layout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/stocks" element={<StocksPage />} />
        <Route path="/stocks/:symbol" element={<StockDetailPage />} />
        <Route path="/funds" element={<FundsPage />} />
        <Route path="/funds/:symbol" element={<FundDetailPage />} />
        <Route path="/portfolio" element={<PortfolioPage />} />
        <Route path="/analysis" element={<AnalysisPage />} />
        <Route path="/backtest" element={<BacktestPage />} />
        <Route path="/lab" element={<LabPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
