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
    <div className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-2xl font-semibold mb-4">Yasal Uyarı / Sorumluluk Reddi</h1>
      <Card>
        <CardContent className="pt-4">
          <pre className="whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground max-h-[60vh] overflow-y-auto">
            {full.isLoading ? "Yükleniyor…" : full.data}
          </pre>
        </CardContent>
      </Card>
      <div className="mt-6 flex justify-end">
        <Button onClick={accept} disabled={submitting}>
          {submitting ? "Kaydediliyor…" : "Okudum, kabul ediyorum"}
        </Button>
      </div>
    </div>
  );
}
