import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Trash2, ArrowRightLeft, ChevronDown } from "lucide-react";
import {
  PageHeader,
  HeroNotice,
  LoadingBlock,
  ErrorBlock,
  EmptyBlock,
  SectionTitle,
  ActionBadge,
  ChangeText,
  StatCard,
  AnimatedNumber,
} from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DonutChart } from "@/components/DonutChart";
import { usePortfolio, useDeletePosition } from "@/lib/queries";
import { ASSET_CLASS_LABELS } from "@/lib/types";
import { fmtMoney, fmtQty, cn } from "@/lib/utils";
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
        <Button onClick={() => setFormOpen(true)}>
          <Plus className="h-4 w-4" />
          Yeni Pozisyon
        </Button>
      </PageHeader>

      <HeroNotice>
        <strong className="font-semibold">Yatırım tavsiyesi değildir.</strong> Portföy verileriniz
        yalnızca bu bilgisayarda, localde tutulur; hiçbir dış servise gönderilmez.
      </HeroNotice>

      {portfolio.isLoading ? (
        <LoadingBlock />
      ) : portfolio.isError ? (
        <ErrorBlock error={portfolio.error} />
      ) : (
        data &&
        s && (
          <>
            <div className="stagger grid gap-4 sm:grid-cols-3">
              <StatCard
                label="Toplam Maliyet"
                value={
                  <AnimatedNumber value={s.total_cost_basis} format={(v) => fmtMoney(v, "TRY")} />
                }
              />
              <StatCard
                label="Güncel Değer"
                value={
                  <AnimatedNumber
                    value={s.total_market_value ?? null}
                    format={(v) => fmtMoney(v, "TRY")}
                  />
                }
                sub={`${s.priced_count}/${s.positions_count} pozisyon fiyatlandı`}
              />
              <StatCard
                label="Toplam K/Z"
                value={
                  s.total_pnl != null ? (
                    <AnimatedNumber value={s.total_pnl} format={(v) => fmtMoney(v, "TRY")} />
                  ) : (
                    "—"
                  )
                }
                accent={s.total_pnl == null ? undefined : s.total_pnl >= 0 ? "pos" : "neg"}
                sub={
                  s.total_pnl != null && s.total_cost_basis ? (
                    <ChangeText value={(s.total_pnl / s.total_cost_basis) * 100} withIcon />
                  ) : undefined
                }
              />
            </div>

            {(Object.keys(s.by_asset_class).length > 0 || s.by_position.length > 0) && (
              <div className="stagger mt-4 grid gap-4 md:grid-cols-2">
                {Object.keys(s.by_asset_class).length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="text-base">Varlık Sınıfı Dağılımı</CardTitle>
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
                      <CardTitle className="text-base">Pozisyon Dağılımı</CardTitle>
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

            <SectionTitle>Pozisyonlar</SectionTitle>
            {!data.items.length ? (
              <EmptyBlock>Henüz pozisyon eklenmedi. "Yeni Pozisyon" ile başlayın.</EmptyBlock>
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

function PositionsTable({
  items,
  onTx,
  onDelete,
}: {
  items: Position[];
  onTx: (id: number, label: string) => void;
  onDelete: (id: number) => void;
}) {
  const [expanded, setExpanded] = useState<number | null>(null);

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Pozisyon</TableHead>
          <TableHead>Sınıf</TableHead>
          <TableHead className="text-right">Miktar</TableHead>
          <TableHead className="text-right">Ort. Maliyet</TableHead>
          <TableHead className="text-right">Güncel Fiyat</TableHead>
          <TableHead className="text-right">Değer</TableHead>
          <TableHead className="text-right">K/Z</TableHead>
          <TableHead>Tavsiye</TableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((i) => {
          const hasDetail =
            !!i.stance && (i.stance.reasons.length > 0 || i.stance.counter_points.length > 0);
          const open = expanded === i.id;
          return (
            <Fragment key={i.id}>
              <TableRow
                className={cn(hasDetail && "cursor-pointer", open && "bg-muted/40")}
                onClick={hasDetail ? () => setExpanded(open ? null : i.id) : undefined}
              >
                <TableCell>
                  <div className="flex items-center gap-1.5">
                    {hasDetail && (
                      <ChevronDown
                        className={cn(
                          "h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform",
                          open && "rotate-180",
                        )}
                      />
                    )}
                    {i.symbol ? (
                      <Link
                        to={`/stocks/${i.symbol}`}
                        className="font-medium hover:text-primary hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {i.label}
                      </Link>
                    ) : (
                      <span className="font-medium">{i.label}</span>
                    )}
                  </div>
                  {i.notes && (
                    <div className="ml-5 text-2xs text-muted-foreground">{i.notes}</div>
                  )}
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {ASSET_CLASS_LABELS[i.asset_class] ?? i.asset_class}
                </TableCell>
                <TableCell className="text-right tabular-nums">{fmtQty(i.quantity)}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {fmtMoney(i.avg_cost, i.currency)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {i.last_price != null ? (
                    fmtMoney(i.last_price, i.currency)
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </TableCell>
                <TableCell className="text-right font-medium tabular-nums">
                  {fmtMoney(i.market_value, "TRY")}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {i.pnl != null ? (
                    <div className="flex flex-col items-end">
                      <span className={cn(i.pnl >= 0 ? "text-pos" : "text-neg", "font-medium")}>
                        {fmtMoney(i.pnl, "TRY")}
                      </span>
                      {i.pnl_pct != null && (
                        <ChangeText value={i.pnl_pct} className="text-2xs" />
                      )}
                    </div>
                  ) : (
                    <span className="text-2xs text-muted-foreground">fiyat yok</span>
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
                    <span className="text-2xs text-muted-foreground">veri yok</span>
                  ) : (
                    <span className="text-2xs text-muted-foreground">—</span>
                  )}
                </TableCell>
                <TableCell onClick={(e) => e.stopPropagation()}>
                  <div className="flex gap-1">
                    <Button size="icon" variant="ghost" title="İşlem ekle" onClick={() => onTx(i.id, i.label)}>
                      <ArrowRightLeft className="h-4 w-4" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      title="Sil"
                      className="text-muted-foreground hover:text-neg"
                      onClick={() => onDelete(i.id)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
              {hasDetail && open && (
                <TableRow className="hover:bg-transparent">
                  <TableCell colSpan={9} className="bg-muted/20 py-4">
                    <div className="grid animate-fade-in-down gap-4 sm:grid-cols-2">
                      {i.stance!.reasons.length > 0 && (
                        <div>
                          <div className="mb-1.5 inline-flex rounded-md bg-pos/12 px-2 py-0.5 text-2xs font-semibold text-pos">
                            LEHTE
                          </div>
                          <ul className="space-y-1 text-sm text-muted-foreground">
                            {i.stance!.reasons.map((r, ri) => (
                              <li key={ri} className="flex gap-2">
                                <span className="text-pos">✓</span>
                                {r}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {i.stance!.counter_points.length > 0 && (
                        <div>
                          <div className="mb-1.5 inline-flex rounded-md bg-neg/12 px-2 py-0.5 text-2xs font-semibold text-neg">
                            KARŞI SENARYO
                          </div>
                          <ul className="space-y-1 text-sm text-muted-foreground">
                            {i.stance!.counter_points.map((r, ri) => (
                              <li key={ri} className="flex gap-2">
                                <span className="text-neg">!</span>
                                {r}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              )}
            </Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}
