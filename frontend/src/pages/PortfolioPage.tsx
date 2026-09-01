import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, HeroNotice, LoadingBlock, ErrorBlock, EmptyBlock, SectionTitle, ActionBadge } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DonutChart } from "@/components/DonutChart";
import { usePortfolio, useDeletePosition } from "@/lib/queries";
import { ASSET_CLASS_LABELS } from "@/lib/types";
import { fmtMoney, fmtQty, fmtPct, changeClass, cn } from "@/lib/utils";
import { PositionFormDialog } from "./portfolio/PositionFormDialog";
import { TransactionDialog } from "./portfolio/TransactionDialog";
import { ActionPlan } from "./portfolio/ActionPlan";
import type { Position } from "@/lib/types";

export function PortfolioPage() {
  const portfolio = usePortfolio();
  const deletePos = useDeletePosition();
  const [formOpen, setFormOpen] = useState(false);
  const [txPosition, setTxPosition] = useState<{ id: number; label: string } | null>(null);

  const data = portfolio.data;
  const s = data?.summary;

  return (
    <div>
      <PageHeader title="Portföy">
        <Button onClick={() => setFormOpen(true)}>＋ Yeni Pozisyon</Button>
      </PageHeader>

      <HeroNotice>
        <strong>Yatırım tavsiyesi değildir.</strong> Portföy verileriniz yalnızca bu bilgisayarda,
        localde tutulur; hiçbir dış servise gönderilmez.
      </HeroNotice>

      {portfolio.isLoading ? (
        <LoadingBlock />
      ) : portfolio.isError ? (
        <ErrorBlock error={portfolio.error} />
      ) : (
        data &&
        s && (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <SummaryCard title="Toplam Maliyet" value={fmtMoney(s.total_cost_basis, "TRY")} />
              <SummaryCard
                title="Güncel Değer"
                value={fmtMoney(s.total_market_value, "TRY")}
                sub={`${s.priced_count}/${s.positions_count} pozisyon fiyatlandı`}
              />
              <SummaryCard
                title="Toplam K/Z"
                value={
                  <span className={changeClass(s.total_pnl)}>
                    {fmtMoney(s.total_pnl, "TRY")}
                    {s.total_pnl != null && s.total_cost_basis
                      ? ` (${fmtPct((s.total_pnl / s.total_cost_basis) * 100)})`
                      : ""}
                  </span>
                }
              />
            </div>

            {(Object.keys(s.by_asset_class).length > 0 || s.by_position.length > 0) && (
              <div className="grid gap-4 md:grid-cols-2 mt-4">
                {Object.keys(s.by_asset_class).length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Varlık Sınıfı Dağılımı</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <DonutChart
                        data={Object.entries(s.by_asset_class).map(([k, v]) => ({
                          name: ASSET_CLASS_LABELS[k] ?? k,
                          value: v,
                        }))}
                      />
                    </CardContent>
                  </Card>
                )}
                {s.by_position.length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Pozisyon Dağılımı (güncel değere göre)</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <DonutChart
                        data={s.by_position.map((p) => ({ name: p.label, value: p.market_value }))}
                      />
                    </CardContent>
                  </Card>
                )}
              </div>
            )}

            {s.by_position.length > 0 && (
              <>
                <SectionTitle>Hisse Bazında Pasta Grafikleri</SectionTitle>
                <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
                  {s.by_position.map((p, idx) => {
                    const total = s.by_position.reduce((a, x) => a + x.market_value, 0);
                    return (
                      <Card key={p.id} className="p-3 text-center">
                        <div className="font-medium text-sm mb-1">
                          {p.label}{" "}
                          <span className="text-muted-foreground">
                            {p.weight_pct != null ? `${p.weight_pct}%` : ""}
                          </span>
                        </div>
                        <DonutChart
                          height={150}
                          showLegend={false}
                          centerColorFrom={idx}
                          data={[
                            { name: p.label, value: p.market_value },
                            { name: "Portföyün geri kalanı", value: Math.max(total - p.market_value, 0) },
                          ]}
                        />
                        <div className="text-xs text-muted-foreground mt-1">
                          {fmtMoney(p.market_value, "TRY")}
                        </div>
                      </Card>
                    );
                  })}
                </div>
              </>
            )}

            <SectionTitle>Pozisyonlar</SectionTitle>
            {!data.items.length ? (
              <EmptyBlock>Henüz pozisyon eklenmedi. "＋ Yeni Pozisyon" ile başlayın.</EmptyBlock>
            ) : (
              <PositionsTable
                items={data.items}
                onTx={(id, label) => setTxPosition({ id, label })}
                onDelete={(id) => {
                  if (confirm("Bu pozisyon ve tüm işlem geçmişi kalıcı olarak silinsin mi?"))
                    deletePos.mutate(id);
                }}
              />
            )}

            <ActionPlan />
          </>
        )
      )}

      <PositionFormDialog open={formOpen} onOpenChange={setFormOpen} />
      <TransactionDialog
        positionId={txPosition?.id ?? null}
        label={txPosition?.label ?? ""}
        onClose={() => setTxPosition(null)}
      />
    </div>
  );
}

function SummaryCard({
  title,
  value,
  sub,
}: {
  title: string;
  value: React.ReactNode;
  sub?: string;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm text-muted-foreground font-medium">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="text-xl font-semibold">{value}</div>
        {sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}
      </CardContent>
    </Card>
  );
}

function PositionsTable({
  items,
  onTx,
  onDelete,
}: {
  items: Position[];
  onTx: (id: number, label: string) => void;
  onDelete: (id: number) => void;
}) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Pozisyon</TableHead>
          <TableHead>Sınıf</TableHead>
          <TableHead>Miktar</TableHead>
          <TableHead>Ort. Maliyet</TableHead>
          <TableHead>Güncel Fiyat</TableHead>
          <TableHead>Değer</TableHead>
          <TableHead>K/Z</TableHead>
          <TableHead>Tavsiye</TableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((i) => (
          <Fragment key={i.id}>
            <TableRow>
              <TableCell>
                {i.symbol ? (
                  <Link to={`/stocks/${i.symbol}`} className="hover:underline font-medium">
                    {i.label}
                  </Link>
                ) : (
                  <span className="font-medium">{i.label}</span>
                )}
                {i.notes && <div className="text-xs text-muted-foreground">{i.notes}</div>}
              </TableCell>
              <TableCell>{ASSET_CLASS_LABELS[i.asset_class] ?? i.asset_class}</TableCell>
              <TableCell>{fmtQty(i.quantity)}</TableCell>
              <TableCell>{fmtMoney(i.avg_cost, i.currency)}</TableCell>
              <TableCell>{i.last_price != null ? fmtMoney(i.last_price, i.currency) : "—"}</TableCell>
              <TableCell>{fmtMoney(i.market_value, "TRY")}</TableCell>
              <TableCell className={changeClass(i.pnl)}>
                {i.pnl != null ? (
                  <>
                    {fmtMoney(i.pnl, "TRY")}
                    {i.pnl_pct != null ? ` (${fmtPct(i.pnl_pct)})` : ""}
                  </>
                ) : (
                  <span className="text-muted-foreground">fiyat yok</span>
                )}
              </TableCell>
              <TableCell>
                {i.stance ? (
                  <ActionBadge
                    action={i.stance.action_label}
                    strong={i.stance.action_strength === "guclu"}
                    outlookLabel={i.stance.outlook_label}
                    size="sm"
                  />
                ) : i.asset_class === "bist" || i.asset_class === "global_equity" ? (
                  <span className="text-xs text-muted-foreground">veri yok</span>
                ) : (
                  <span className="text-xs text-muted-foreground">—</span>
                )}
              </TableCell>
              <TableCell>
                <div className="flex gap-1">
                  <Button size="sm" variant="secondary" onClick={() => onTx(i.id, i.label)}>
                    İşlem
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => onDelete(i.id)}>
                    Sil
                  </Button>
                </div>
              </TableCell>
            </TableRow>
            {i.stance && (i.stance.reasons.length > 0 || i.stance.counter_points.length > 0) && (
              <TableRow className="hover:bg-transparent">
                <TableCell colSpan={9} className="pt-0">
                  <div className="flex flex-wrap gap-4 text-xs text-muted-foreground">
                    {i.stance.reasons.length > 0 && (
                      <div>
                        <span className={cn("rounded px-1.5 py-0.5 font-semibold bg-pos/15 text-pos")}>
                          Lehte
                        </span>
                        <ul className="mt-1 list-disc pl-4">
                          {i.stance.reasons.map((r, ri) => (
                            <li key={ri}>{r}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {i.stance.counter_points.length > 0 && (
                      <div>
                        <span className="rounded px-1.5 py-0.5 font-semibold bg-neg/15 text-neg">
                          Karşı senaryo
                        </span>
                        <ul className="mt-1 list-disc pl-4">
                          {i.stance.counter_points.map((r, ri) => (
                            <li key={ri}>{r}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            )}
          </Fragment>
        ))}
      </TableBody>
    </Table>
  );
}
