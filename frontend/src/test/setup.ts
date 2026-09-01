import "@testing-library/jest-dom/vitest";
import { vi } from "vitest";

// jsdom eksikleri
if (!window.matchMedia) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
}

if (!window.ResizeObserver) {
  window.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}

// SVGElement.getTotalLength (sparkline animasyonu)
if (!(SVGElement.prototype as unknown as { getTotalLength?: unknown }).getTotalLength) {
  (SVGElement.prototype as unknown as { getTotalLength: () => number }).getTotalLength = () => 100;
}

// requestAnimationFrame — jsdom'da var ama zamanlamayı hızlandır
if (!globalThis.requestAnimationFrame) {
  globalThis.requestAnimationFrame = (cb: FrameRequestCallback) =>
    setTimeout(() => cb(performance.now()), 16) as unknown as number;
  globalThis.cancelAnimationFrame = (id: number) => clearTimeout(id);
}
