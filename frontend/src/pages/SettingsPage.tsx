import { useEffect, useState } from "react";
import { PageHeader, HeroNotice, LoadingBlock } from "@/components/common";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSchedule, useUpdateSchedule } from "@/lib/queries";

const INTERVALS = [
  { v: "0", label: "Kapalı" },
  { v: "15", label: "15 dakikada bir" },
  { v: "30", label: "30 dakikada bir" },
  { v: "60", label: "Saatte bir" },
  { v: "180", label: "3 saatte bir" },
];

export function SettingsPage() {
  const schedule = useSchedule();
  const update = useUpdateSchedule();
  const [dailyTime, setDailyTime] = useState("08:30");
  const [interval, setInterval] = useState("0");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (schedule.data) {
      setDailyTime(schedule.data.daily_time);
      setInterval(String(schedule.data.interval_minutes));
    }
  }, [schedule.data]);

  async function save() {
    setSaved(false);
    await update.mutateAsync({ daily_time: dailyTime, interval_minutes: Number(interval) });
    setSaved(true);
  }

  return (
    <div>
      <PageHeader title="Ayarlar" />
      <HeroNotice>
        Veri çekme ve günlük brifing zamanlaması. Tüm veriler yalnızca bu bilgisayarda tutulur.
      </HeroNotice>

      {schedule.isLoading ? (
        <LoadingBlock />
      ) : (
        <Card className="max-w-lg">
          <CardHeader>
            <CardTitle>Zamanlama</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1">
            <Label>Günlük brifing saati (yerel)</Label>
            <Input type="time" value={dailyTime} onChange={(e) => setDailyTime(e.target.value)} />

            <Label>Otomatik veri güncelleme aralığı</Label>
            <Select value={interval} onValueChange={setInterval}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {INTERVALS.map((i) => (
                  <SelectItem key={i.v} value={i.v}>
                    {i.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <div className="pt-4 flex items-center gap-3">
              <Button onClick={save} disabled={update.isPending}>
                {update.isPending ? "Kaydediliyor…" : "Kaydet"}
              </Button>
              {saved && <span className="text-sm text-pos">Kaydedildi.</span>}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
