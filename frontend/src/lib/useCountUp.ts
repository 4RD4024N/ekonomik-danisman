import { useEffect, useRef, useState } from "react";

/** Bir sayıyı yumuşakça hedefe doğru animasyonlar (easeOutExpo).
 *  İlk mount'ta 0'dan; sonraki değişimlerde o an görüntülenen değerden. */
export function useCountUp(target: number | null | undefined, durationMs = 650): number {
  const clean = target == null || !Number.isFinite(target) ? null : target;
  const [display, setDisplay] = useState<number>(clean ?? 0);
  const displayRef = useRef<number>(clean ?? 0);
  displayRef.current = display;

  const prevTarget = useRef<number | null>(clean);

  useEffect(() => {
    if (clean === null) {
      setDisplay(0);
      return;
    }
    if (prevTarget.current === clean) return; // hedef değişmedi
    prevTarget.current = clean;

    const from = displayRef.current;
    const to = clean;
    if (Math.abs(to - from) < 1e-9) {
      setDisplay(to);
      return;
    }

    let raf = 0;
    const start =
      typeof performance !== "undefined" && performance.now ? performance.now() : Date.now();

    const step = () => {
      const now =
        typeof performance !== "undefined" && performance.now ? performance.now() : Date.now();
      const t = Math.min(Math.max((now - start) / durationMs, 0), 1);
      const eased = t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
      setDisplay(from + (to - from) * eased);
      if (t < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [clean, durationMs]);

  return display;
}
