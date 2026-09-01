import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useOpenPosition, usePortfolioInstruments } from "@/lib/queries";
import type { ApiError } from "@/lib/api";

const ASSET_CLASSES = [
  { v: "bist", label: "BIST / Türk hisseleri" },
  { v: "fx", label: "Döviz" },
  { v: "commodity", label: "Emtia / Kıymetli maden" },
  { v: "global_equity", label: "Global hisse / Endeks" },
  { v: "crypto", label: "Kripto" },
  { v: "rate_bond", label: "Faiz / Tahvil" },
  { v: "fund", label: "Fon" },
];
const CURRENCIES = ["TRY", "USD", "EUR"];

export function PositionFormDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
}) {
  const instruments = usePortfolioInstruments();
  const openPosition = useOpenPosition();

  const [instrumentId, setInstrumentId] = useState("");
  const [label, setLabel] = useState("");
  const [assetClass, setAssetClass] = useState("bist");
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [currency, setCurrency] = useState("TRY");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");

  function reset() {
    setInstrumentId("");
    setLabel("");
    setAssetClass("bist");
    setQuantity("");
    setPrice("");
    setCurrency("TRY");
    setNotes("");
    setError("");
  }

  function pickInstrument(id: string) {
    setInstrumentId(id);
    const inst = instruments.data?.items.find((i) => String(i.id) === id);
    if (inst) {
      setAssetClass(inst.asset_class);
      setCurrency(inst.currency);
      setLabel("");
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await openPosition.mutateAsync({
        instrument_id: instrumentId ? Number(instrumentId) : null,
        manual_label: label.trim(),
        asset_class: assetClass,
        quantity: parseFloat(quantity),
        price: parseFloat(price),
        currency,
        notes: notes.trim(),
      });
      reset();
      onOpenChange(false);
    } catch (err) {
      setError((err as ApiError).detail ?? "Kaydetme sırasında hata oluştu");
    }
  }

  return (
    <Dialog open={open} onOpenChange={(v) => (v ? onOpenChange(v) : (reset(), onOpenChange(v)))}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Yeni Pozisyon Aç (ilk alım)</DialogTitle>
          <DialogDescription>
            "500 TL'ye 10 lot aldım" gibi bir işlem girin; miktar ve ortalama maliyet otomatik
            hesaplanır.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={submit} className="space-y-1">
          <Label>Enstrüman (izlenen listeden, opsiyonel)</Label>
          <Select value={instrumentId || "none"} onValueChange={(v) => pickInstrument(v === "none" ? "" : v)}>
            <SelectTrigger>
              <SelectValue placeholder="— Seçilmedi (serbest isim kullan) —" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">— Seçilmedi (serbest isim kullan) —</SelectItem>
              {instruments.data?.items.map((i) => (
                <SelectItem key={i.id} value={String(i.id)}>
                  {i.name} ({i.symbol})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Label>Serbest isim (enstrüman seçilmediyse)</Label>
          <Input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="ör. Mevduat hesabı, özel bir hisse..."
            disabled={!!instrumentId}
          />

          <Label>Varlık sınıfı</Label>
          <Select value={assetClass} onValueChange={setAssetClass}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ASSET_CLASSES.map((a) => (
                <SelectItem key={a.v} value={a.v}>
                  {a.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Label>Alınan miktar (küsüratlı olabilir, ör. 0.35)</Label>
          <Input
            type="number"
            step="any"
            min="0"
            inputMode="decimal"
            required
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
          />

          <Label>Alım fiyatı (birim başına)</Label>
          <Input
            type="number"
            step="any"
            min="0"
            required
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />

          <Label>Para birimi</Label>
          <Select value={currency} onValueChange={setCurrency}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {CURRENCIES.map((c) => (
                <SelectItem key={c} value={c}>
                  {c}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Label>Not (opsiyonel)</Label>
          <Input value={notes} onChange={(e) => setNotes(e.target.value)} />

          {error && <p className="text-sm text-neg pt-2">{error}</p>}

          <div className="flex gap-2 pt-4">
            <Button type="submit" disabled={openPosition.isPending}>
              {openPosition.isPending ? "Kaydediliyor…" : "Kaydet"}
            </Button>
            <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
              Vazgeç
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
