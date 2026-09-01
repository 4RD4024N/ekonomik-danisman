// Paylaşılan JS yardımcı fonksiyonları — tüm sayfalarda tekrarlanan escapeHtml/
// fmtChange/fmtNum/timeAgo tanımları buraya taşındı (PLAN.md § 5.3.3, kullanıcı
// talebi: "arayüzü daha düzgün ve derli toplu hale getir" kapsamındaki DRY
// temizliği). Bundler yok — global fonksiyonlar, base.html bunu her sayfadan
// önce yükler, her template kendi <script> bloğunda doğrudan çağırır.

function escapeHtml(s) {
  const div = document.createElement('div');
  div.textContent = s;
  return div.innerHTML;
}

function fmtChange(pct) {
  if (pct === null || pct === undefined) return '<span class="muted">—</span>';
  const cls = pct > 0 ? 'pos' : (pct < 0 ? 'neg' : 'flat');
  const sign = pct > 0 ? '+' : '';
  return `<span class="change ${cls}">${sign}${pct.toFixed(2)}%</span>`;
}

function fmtNum(v, opts) {
  if (v === null || v === undefined) return '—';
  return v.toLocaleString('tr-TR', opts || { maximumFractionDigits: 2 });
}

function timeAgo(isoString) {
  if (!isoString) return '';
  const diffMs = Date.now() - new Date(isoString + 'Z').getTime();
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return 'az önce';
  if (mins < 60) return `${mins} dk önce`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} sa önce`;
  return `${Math.floor(hours / 24)} gün önce`;
}

// Sayı sayacı: bir DOM elementinin metnini eski değerden yeniye doğru
// yumuşakça artırır/azaltır (canlı güncellenen kartlarda kullanılmak üzere).
function animateNumber(el, from, to, duration = 500, opts) {
  if (!el) return;
  const start = performance.now();
  const fmt = (v) => v.toLocaleString('tr-TR', opts || { maximumFractionDigits: 2 });
  function tick(now) {
    const t = Math.min((now - start) / duration, 1);
    el.textContent = fmt(from + (to - from) * t);
    if (t < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

// SSE ile (veya herhangi bir yeniden yükleme sonrası) güncellenen bir kart/
// bölüme kısa süreli, yumuşak bir vurgulama animasyonu ekler.
function flashUpdate(el) {
  if (!el) return;
  el.classList.remove('flash-update');
  // reflow tetikle ki animasyon art arda çağrılarda da tekrar oynasın
  void el.offsetWidth;
  el.classList.add('flash-update');
}
