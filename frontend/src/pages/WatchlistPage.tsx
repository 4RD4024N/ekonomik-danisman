import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, Plus, Check, X, ArrowUpRight } from "lucide-react";
import { PageHeader, HeroNotice, SectionTitle, SkeletonCards, EmptyBlock } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { SearchResult } from "@/lib/types";

/** Hisse ve Fon sayfalarının ortak gövdesi — sadece endpoint önekleri değişir. */
export function WatchlistPage({ kind }: { kind: "stocks" | "funds" }) {
  const qc = useQueryClient();
  const base = `/api/${kind}`;
  const detailPath = kind === "stocks" ? "/stocks" : "/funds";
  const [q, setQ] = useState("");

  const watched = useQuery({
    queryKey: [`watched-${kind}`],
    queryFn: () =>
      api.get<{ items: { id: number; symbol: string; name: string }[] }>(`${base}/watched`),
  });

  const search = useQuery({
    queryKey: [`${kind}-search`, q],
    queryFn: () => api.get<{ items: SearchResult[] }>(`${base}/search?q=${encodeURIComponent(q)}`),
    enabled: q.trim().length >= 2,
  });

  const add = useMutation({
    mutationFn: (body: { symbol: string; name: string }) => api.post(`${base}/add`, body),
    onSuccess: () => {
      setQ("");
      qc.invalidateQueries({ queryKey: [`watched-${kind}`] });
    },
  });

  const remove = useMutation({
    mutationFn: (symbol: string) => api.del(`${base}/${encodeURIComponent(symbol)}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: [`watched-${kind}`] }),
  });

  const title = kind === "stocks" ? "BIST Hisseleri" : "TEFAS Fonları";
  const subtitle =
    kind === "stocks"
      ? "Şirket ismi veya sembolle arayıp izleme listenize ekleyin. Eklenen hisseler günlük veri çekimine, teknik sinyallere ve analiz raporuna dahil olur."
      : "Fon adı veya koduyla arayıp izleme listenize ekleyin. TEFAS para piyasası, borçlanma ve döviz fonları desteklenir.";
  const placeholder =
    kind === "stocks" ? "aselsan, THY, garanti…" : "para piyasası, AFA, borçlanma…";

  return (
    <div>
      <PageHeader title={title} subtitle={subtitle} />
      <HeroNotice>
        <strong className="font-semibold">Yatırım tavsiyesi değildir.</strong> Aşağıdaki veriler
        bilgilendirme amaçlıdır.
      </HeroNotice>

      <div className="relative max-w-xl">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={placeholder}
          className="pl-9"
        />
      </div>

      {q.trim().length >= 2 && (
        <div className="mt-3 max-w-xl space-y-1.5">
          {search.isLoading ? (
            <p className="text-sm text-muted-foreground">Aranıyor…</p>
          ) : !search.data?.items.length ? (
            <p className="text-sm text-muted-foreground">Sonuç bulunamadı.</p>
          ) : (
            search.data.items.map((i) => (
              <div
                key={i.symbol}
                className="flex items-center justify-between rounded-lg border border-border bg-card px-3.5 py-2.5"
              >
                <div className="min-w-0">
                  <span className="font-semibold">{i.symbol}</span>{" "}
                  <span className="text-sm text-muted-foreground">{i.name}</span>
                </div>
                {i.already_added ? (
                  <span className="inline-flex items-center gap-1 text-sm text-pos">
                    <Check className="h-4 w-4" /> Eklendi
                  </span>
                ) : (
                  <Button
                    size="sm"
                    disabled={add.isPending}
                    onClick={() => add.mutate({ symbol: i.symbol, name: i.name })}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Ekle
                  </Button>
                )}
              </div>
            ))
          )}
        </div>
      )}

      <SectionTitle>İzleme Listeniz</SectionTitle>
      {watched.isLoading ? (
        <SkeletonCards count={6} className="lg:grid-cols-3" />
      ) : !watched.data?.items.length ? (
        <EmptyBlock>Henüz eklenmedi. Yukarıdan arayıp ekleyebilirsiniz.</EmptyBlock>
      ) : (
        <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {watched.data.items.map((i) => (
            <Card key={i.id} interactive className="group p-4">
              <div className="flex items-start justify-between gap-2">
                <Link
                  to={`${detailPath}/${i.symbol}`}
                  className="inline-flex items-center gap-1 font-semibold hover:text-primary"
                >
                  {i.symbol}
                  <ArrowUpRight className="h-3.5 w-3.5 opacity-0 transition-opacity group-hover:opacity-100" />
                </Link>
                <button
                  className="rounded-md p-1 text-muted-foreground opacity-0 transition-all hover:bg-secondary hover:text-neg group-hover:opacity-100"
                  title="Çıkar"
                  onClick={() => {
                    if (confirm(`${i.symbol} izleme listenizden çıkarılsın mı?`))
                      remove.mutate(i.symbol);
                  }}
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="mt-1 text-sm text-muted-foreground leading-snug">{i.name}</p>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
