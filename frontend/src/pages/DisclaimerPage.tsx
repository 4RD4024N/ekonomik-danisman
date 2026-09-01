import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export function DisclaimerPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [submitting, setSubmitting] = useState(false);

  const full = useQuery({
    queryKey: ["disclaimer-full"],
    queryFn: async () => {
      const res = await fetch("/disclaimer/full");
      return res.text();
    },
  });

  async function accept() {
    setSubmitting(true);
    await fetch("/disclaimer/accept", { method: "POST", redirect: "manual" });
    await qc.invalidateQueries({ queryKey: ["health"] });
    navigate("/", { replace: true });
  }

  return (
    <div className="mx-auto min-h-full max-w-3xl px-4 py-12">
      <div className="mb-6 flex items-center gap-3">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-warn/15 text-lg">⚠️</span>
        <h1 className="text-2xl font-bold tracking-tight">Yasal Uyarı / Sorumluluk Reddi</h1>
      </div>
      <Card>
        <CardContent className="pt-5">
          <pre className="max-h-[58vh] overflow-y-auto whitespace-pre-wrap font-sans text-sm leading-relaxed text-muted-foreground">
            {full.isLoading ? "Yükleniyor…" : full.data}
          </pre>
        </CardContent>
      </Card>
      <div className="mt-6 flex justify-end">
        <Button size="lg" onClick={accept} disabled={submitting}>
          {submitting ? "Kaydediliyor…" : "Okudum, kabul ediyorum"}
        </Button>
      </div>
    </div>
  );
}
