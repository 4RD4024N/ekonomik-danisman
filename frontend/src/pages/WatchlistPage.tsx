import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader, HeroNotice, SectionTitle, LoadingBlock, EmptyBlock } from "@/components/common";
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
    queryFn: () => api.get<{ items: { id: number; symbol: string; name: string }[] }>(`${base}/watched`),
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
  const placeholder =
    kind === "stocks"
      ? "Şirket ismi veya sembol (ör. aselsan, THY, garanti)…"
      : "Fon adı veya kodu (ör. para piyasası, AFA)…";

  return (
    <div>
      <PageHeader title={title} />
      <HeroNotice>
        <strong>Yatırım tavsiyesi değildir.</strong> Aşağıdaki veriler bilgilendirme amaçlıdır.
      </HeroNotice>

      <Input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder={placeholder}
        className="max-w-xl"
      />

      {q.trim().length >= 2 && (
        <div className="mt-3 space-y-1.5">
          {search.isLoading ? (
            <p className="text-sm text-muted-foreground">Aranıyor…</p>
          ) : !search.data?.items.length ? (
            <p className="text-sm text-muted-foreground">Sonuç bulunamadı.</p>
          ) : (
            search.data.items.map((i) => (
              <div
                key={i.symbol}
                className="flex items-center justify-between rounded-lg border border-border px-3 py-2"
              >
                <div>
                  <span className="font-semibold">{i.symbol}</span>{" "}
                  <span className="text-sm text-muted-foreground">{i.name}</span>
                </div>
                {i.already_added ? (
                  <span className="text-sm text-muted-foreground">✓ Eklendi</span>
                ) : (
                  <Button
                    size="sm"
                    disabled={add.isPending}
                    onClick={() => add.mutate({ symbol: i.symbol, name: i.name })}
                  >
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
        <LoadingBlock />
      ) : !watched.data?.items.length ? (
        <EmptyBlock>Henüz eklenmedi. Yukarıdan arayıp ekleyebilirsiniz.</EmptyBlock>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {watched.data.items.map((i) => (
            <Card key={i.id} className="p-3">
              <Link to={`${detailPath}/${i.symbol}`} className="font-semibold hover:underline">
                {i.symbol}
              </Link>
              <p className="text-sm text-muted-foreground mt-0.5">{i.name}</p>
              <Button
                size="sm"
                variant="ghost"
                className="mt-2"
                onClick={() => {
                  if (confirm(`${i.symbol} izleme listenizden çıkarılsın mı?`)) remove.mutate(i.symbol);
                }}
              >
                Çıkar
              </Button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
