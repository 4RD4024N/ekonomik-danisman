import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAddTransaction, useTransactions } from "@/lib/queries";
import { fmtDateTime, fmtNum, fmtQty } from "@/lib/utils";
import type { ApiError } from "@/lib/api";

export function TransactionDialog({
  positionId,
  label,
  onClose,
}: {
  positionId: number | null;
  label: string;
  onClose: () => void;
}) {
  const open = positionId !== null;
  const history = useTransactions(positionId);
  const addTx = useAddTransaction(positionId ?? 0);

  const [type, setType] = useState<"buy" | "sell">("buy");
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [notes, setNotes] = useState("");
  const [msg, setMsg] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setMsg("");
    try {
      await addTx.mutateAsync({ type, quantity: parseFloat(quantity), price: parseFloat(price), notes: notes.trim() });
      setQuantity("");
      setPrice("");
      setNotes("");
      setMsg("Kaydedildi.");
    } catch (err) {
      setMsg("Hata: " + ((err as ApiError).detail ?? "bilinmeyen hata"));
    }
  }

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>İşlem Ekle — {label}</DialogTitle>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-1">
          <Label>İşlem tipi</Label>
          <Select value={type} onValueChange={(v) => setType(v as "buy" | "sell")}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="buy">Alım (BUY)</SelectItem>
              <SelectItem value="sell">Satım (SELL)</SelectItem>
            </SelectContent>
          </Select>

          <Label>Miktar (küsüratlı olabilir)</Label>
          <Input type="number" step="any" min="0" inputMode="decimal" required value={quantity} onChange={(e) => setQuantity(e.target.value)} />

          <Label>Fiyat (birim başına)</Label>
          <Input type="number" step="any" min="0" required value={price} onChange={(e) => setPrice(e.target.value)} />

          <Label>Not (opsiyonel)</Label>
          <Input value={notes} onChange={(e) => setNotes(e.target.value)} />

          {msg && <p className="text-sm pt-2 text-muted-foreground">{msg}</p>}

          <div className="flex gap-2 pt-4">
            <Button type="submit" disabled={addTx.isPending}>
              {addTx.isPending ? "Kaydediliyor…" : "Kaydet"}
            </Button>
            <Button type="button" variant="secondary" onClick={onClose}>
              Kapat
            </Button>
          </div>
        </form>

        <div className="border-t border-border pt-3 mt-2">
          <div className="text-xs uppercase text-muted-foreground mb-2">İşlem Geçmişi</div>
          {history.isLoading ? (
            <p className="text-sm text-muted-foreground">Yükleniyor…</p>
          ) : !history.data?.items.length ? (
            <p className="text-sm text-muted-foreground">Henüz işlem yok.</p>
          ) : (
            <div className="space-y-1.5">
              {history.data.items.map((t) => (
                <div key={t.id} className="flex items-center gap-3 text-sm">
                  <span
                    className={
                      "rounded px-1.5 py-0.5 text-xs font-semibold " +
                      (t.type === "buy" ? "bg-pos/15 text-pos" : "bg-neg/15 text-neg")
                    }
                  >
                    {t.type === "buy" ? "ALIM" : "SATIM"}
                  </span>
                  <span>
                    {fmtQty(t.quantity)} × {fmtNum(t.price)}
                  </span>
                  <span className="text-xs text-muted-foreground">{fmtDateTime(t.executed_at)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
