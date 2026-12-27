// Draws the demo shop's product pictures (original vector art, no third-party photos) and
// saves them as JPEG files that scripts/seed_demo.py uploads. Most products now use a photo
// listed in scripts/seed_images/CREDITS.md: those are skipped unless --force is given.
//
//   cd apps/web && node tools/product-art.mjs                    # every product without a photo
//   cd apps/web && node tools/product-art.mjs mou-001            # some of them
//   cd apps/web && node tools/product-art.mjs --force mou-001    # replace a photo with the drawing
//
// Output: scripts/seed_images/<sku>.jpg, 800 x 800.
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), "../../../scripts/seed_images");
const S = 800;

let uid = 0;
const id = (name) => `${name}${++uid}`;

// Every product is shot on the same light-grey studio sweep, so a shelf of them reads as one set.
const STUDIO = ["#f6f7f8", "#dde1e6"];

function scene(body, shadowWidth = 300) {
  const [bg1, bg2] = STUDIO;
  const g = id("bg");
  const sh = id("sh");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${S}" height="${S}" viewBox="0 0 ${S} ${S}">
  <defs>
    <radialGradient id="${g}" cx="50%" cy="38%" r="75%"><stop offset="0" stop-color="${bg1}"/><stop offset="1" stop-color="${bg2}"/></radialGradient>
    <radialGradient id="${sh}" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#0f172a" stop-opacity=".28"/><stop offset="1" stop-color="#0f172a" stop-opacity="0"/></radialGradient>
  </defs>
  <rect width="${S}" height="${S}" fill="url(#${g})"/>
  <ellipse cx="400" cy="640" rx="${shadowWidth}" ry="34" fill="url(#${sh})"/>
  ${body}
</svg>`;
}

function lin(c1, c2, vertical = true) {
  const g = id("lg");
  return {
    id: g,
    def: `<linearGradient id="${g}" x1="0" y1="0" x2="${vertical ? 0 : 1}" y2="${vertical ? 1 : 0}"><stop offset="0" stop-color="${c1}"/><stop offset="1" stop-color="${c2}"/></linearGradient>`,
  };
}

// ── Mice ──────────────────────────────────────────────────────────────────────
function mouse({ top, bottom, wheel, accent, glow, side = false }) {
  const body = lin(top, bottom);
  return `<defs>${body.def}</defs>
  ${glow ? `<ellipse cx="400" cy="628" rx="170" ry="26" fill="${glow}" opacity=".45"/>` : ""}
  <path d="M400 150 C510 150 560 240 560 360 C560 520 500 620 400 620 C300 620 240 520 240 360 C240 240 290 150 400 150Z" fill="url(#${body.id})"/>
  <path d="M400 150 C300 150 250 230 244 330 L400 330Z" fill="#fff" opacity=".10"/>
  <path d="M400 160 L400 330" stroke="#0f172a" stroke-opacity=".25" stroke-width="4"/>
  <path d="M246 330 Q400 350 554 330" stroke="#0f172a" stroke-opacity=".18" stroke-width="4" fill="none"/>
  <rect x="386" y="200" width="28" height="70" rx="14" fill="${wheel}"/>
  <rect x="392" y="212" width="16" height="46" rx="8" fill="#fff" opacity=".25"/>
  ${accent ? `<path d="M290 470 Q400 520 510 470" stroke="${accent}" stroke-width="10" stroke-linecap="round" fill="none"/>` : ""}
  ${side ? `<rect x="226" y="330" width="18" height="70" rx="8" fill="${wheel}"/><rect x="230" y="420" width="12" height="40" rx="6" fill="${wheel}"/>` : ""}
  <path d="M300 200 Q330 170 370 162" stroke="#fff" stroke-opacity=".45" stroke-width="10" stroke-linecap="round" fill="none"/>`;
}

function verticalMouse() {
  const body = lin("#475569", "#1e293b");
  return `<defs>${body.def}</defs>
  <path d="M290 600 C250 520 260 330 330 230 C380 160 470 150 520 210 C570 270 560 420 540 520 C530 580 500 610 440 615 Z" fill="url(#${body.id})"/>
  <path d="M340 240 C390 175 470 170 510 220 C470 215 420 230 380 280Z" fill="#fff" opacity=".12"/>
  <path d="M520 215 C560 270 555 400 542 470 L480 450 C495 380 500 290 470 240Z" fill="#94a3b8"/>
  <rect x="488" y="268" width="22" height="58" rx="11" fill="#0f172a" transform="rotate(12 499 297)"/>
  <circle cx="420" cy="420" r="10" fill="#38bdf8"/>
  <path d="M300 590 Q420 610 520 600" stroke="#0f172a" stroke-opacity=".35" stroke-width="6" fill="none"/>`;
}

// ── Keyboards ─────────────────────────────────────────────────────────────────
function keyboard({ x = 120, y = 300, w = 560, h = 230, cols = 15, rows = 5, frame, key, keyTop, accentKeys = [], round = false, glow }) {
  const body = lin(frame[0], frame[1]);
  const pad = 22;
  const kw = (w - pad * 2) / cols;
  const kh = (h - pad * 2) / rows;
  let keys = "";
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const kx = x + pad + c * kw + 3;
      const ky = y + pad + r * kh + 3;
      if (r === rows - 1 && c > 3 && c < cols - 4) {
        if (c === 4) keys += `<rect x="${kx}" y="${ky}" width="${kw * (cols - 8) - 6}" height="${kh - 6}" rx="${round ? 12 : 6}" fill="${key}"/>`;
        continue;
      }
      const fill = accentKeys.includes(`${r}:${c}`) ? keyTop : key;
      keys += round
        ? `<rect x="${kx}" y="${ky}" width="${kw - 6}" height="${kh - 6}" rx="${Math.min(kw, kh) / 2 - 3}" fill="${fill}"/>`
        : `<rect x="${kx}" y="${ky}" width="${kw - 6}" height="${kh - 6}" rx="6" fill="${fill}"/><rect x="${kx + 4}" y="${ky + 3}" width="${kw - 14}" height="${kh - 16}" rx="4" fill="#fff" opacity=".08"/>`;
    }
  }
  return `<defs>${body.def}</defs>
  ${glow ? `<rect x="${x - 10}" y="${y + h - 20}" width="${w + 20}" height="40" rx="20" fill="${glow}" opacity=".35"/>` : ""}
  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${round ? 30 : 20}" fill="url(#${body.id})"/>
  <rect x="${x + 6}" y="${y + 6}" width="${w - 12}" height="16" rx="8" fill="#fff" opacity=".12"/>
  ${keys}`;
}

// ── Headphones / audio ────────────────────────────────────────────────────────
function overEar({ band, cup, cushion, accent, mic = false }) {
  const b = lin(band[0], band[1]);
  const c = lin(cup[0], cup[1]);
  return `<defs>${b.def}${c.def}</defs>
  <path d="M230 420 C230 230 310 150 400 150 C490 150 570 230 570 420" stroke="url(#${b.id})" stroke-width="34" fill="none" stroke-linecap="round"/>
  <path d="M262 400 C262 255 325 196 400 196 C475 196 538 255 538 400" stroke="${cushion}" stroke-width="14" fill="none" stroke-linecap="round" opacity=".7"/>
  <rect x="180" y="380" width="120" height="210" rx="56" fill="url(#${c.id})"/>
  <rect x="500" y="380" width="120" height="210" rx="56" fill="url(#${c.id})"/>
  <rect x="272" y="400" width="40" height="170" rx="20" fill="${cushion}"/>
  <rect x="488" y="400" width="40" height="170" rx="20" fill="${cushion}"/>
  <rect x="198" y="410" width="20" height="90" rx="10" fill="#fff" opacity=".18"/>
  ${accent ? `<circle cx="240" cy="485" r="26" fill="none" stroke="${accent}" stroke-width="8"/><circle cx="560" cy="485" r="26" fill="none" stroke="${accent}" stroke-width="8"/>` : ""}
  ${mic ? `<path d="M210 560 C200 640 280 660 340 630" stroke="${cup[1]}" stroke-width="14" fill="none" stroke-linecap="round"/><rect x="330" y="612" width="44" height="30" rx="15" fill="${accent}"/>` : ""}`;
}

function earbudsCase() {
  const c = lin("#ffffff", "#e2e8f0");
  return `<defs>${c.def}</defs>
  <rect x="250" y="330" width="300" height="250" rx="110" fill="url(#${c.id})" stroke="#cbd5e1" stroke-width="3"/>
  <path d="M252 430 H548" stroke="#cbd5e1" stroke-width="4"/>
  <circle cx="400" cy="500" r="7" fill="#22c55e"/>
  <g transform="rotate(-18 300 250)"><ellipse cx="300" cy="240" rx="54" ry="62" fill="#f8fafc" stroke="#cbd5e1" stroke-width="3"/><rect x="284" y="270" width="32" height="110" rx="16" fill="#f8fafc" stroke="#cbd5e1" stroke-width="3"/><ellipse cx="292" cy="228" rx="22" ry="18" fill="#94a3b8"/></g>
  <g transform="rotate(18 500 250)"><ellipse cx="500" cy="240" rx="54" ry="62" fill="#f8fafc" stroke="#cbd5e1" stroke-width="3"/><rect x="484" y="270" width="32" height="110" rx="16" fill="#f8fafc" stroke="#cbd5e1" stroke-width="3"/><ellipse cx="508" cy="228" rx="22" ry="18" fill="#94a3b8"/></g>`;
}

function wiredEarbuds() {
  return `<path d="M300 260 C300 380 360 420 400 470 C440 420 500 380 500 260" stroke="#334155" stroke-width="8" fill="none"/>
  <path d="M400 470 C400 540 380 590 420 630" stroke="#334155" stroke-width="8" fill="none"/>
  <rect x="388" y="440" width="24" height="44" rx="10" fill="#0f172a"/>
  <rect x="404" y="618" width="34" height="50" rx="6" fill="#94a3b8"/><rect x="414" y="664" width="14" height="40" rx="4" fill="#cbd5e1"/>
  <g transform="rotate(-25 290 220)"><ellipse cx="290" cy="220" rx="46" ry="52" fill="#1e293b"/><ellipse cx="290" cy="200" rx="30" ry="26" fill="#64748b"/><rect x="278" y="250" width="24" height="44" rx="10" fill="#1e293b"/></g>
  <g transform="rotate(25 510 220)"><ellipse cx="510" cy="220" rx="46" ry="52" fill="#1e293b"/><ellipse cx="510" cy="200" rx="30" ry="26" fill="#64748b"/><rect x="498" y="250" width="24" height="44" rx="10" fill="#1e293b"/></g>`;
}

// ── Monitors ──────────────────────────────────────────────────────────────────
function monitor({ w, h, wallpaper, stand, bezel = "#0f172a", base = "#334155" }) {
  const x = 400 - w / 2;
  const y = 380 - h / 2;
  const wp = lin(wallpaper[0], wallpaper[1], false);
  const wave = `<path d="M${x + 14} ${y + h * 0.7} C${x + w * 0.3} ${y + h * 0.45} ${x + w * 0.6} ${y + h * 0.95} ${x + w - 14} ${y + h * 0.55} L${x + w - 14} ${y + h - 14} L${x + 14} ${y + h - 14}Z" fill="${wallpaper[2]}" opacity=".7"/>`;
  return `<defs>${wp.def}</defs>
  <path d="M370 ${y + h} L430 ${y + h} L445 600 L355 600Z" fill="${stand}"/>
  <rect x="260" y="595" width="280" height="22" rx="11" fill="${base}"/>
  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" fill="${bezel}"/>
  <rect x="${x + 14}" y="${y + 14}" width="${w - 28}" height="${h - 28}" rx="6" fill="url(#${wp.id})"/>
  ${wave}
  <path d="M${x + 14} ${y + 14} L${x + w * 0.45} ${y + 14} L${x + w * 0.25} ${y + h - 14} L${x + 14} ${y + h - 14}Z" fill="#fff" opacity=".07"/>`;
}

// ── Laptop accessories ────────────────────────────────────────────────────────
function coolingPad() {
  const top = lin("#334155", "#0f172a");
  let fans = "";
  for (const [cx, cy, r] of [[400, 380, 85], [250, 300, 50], [550, 300, 50], [250, 470, 50], [550, 470, 50]]) {
    fans += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="#020617"/><circle cx="${cx}" cy="${cy}" r="${r - 6}" fill="none" stroke="#38bdf8" stroke-width="4" opacity=".8"/>`;
    for (let a = 0; a < 360; a += 45) fans += `<path d="M${cx} ${cy} q${r * 0.3} ${-r * 0.55} ${r * 0.75} ${-r * 0.2}" stroke="#475569" stroke-width="${r / 7}" fill="none" stroke-linecap="round" transform="rotate(${a} ${cx} ${cy})"/>`;
    fans += `<circle cx="${cx}" cy="${cy}" r="${r / 4.5}" fill="#334155"/>`;
  }
  return `<defs>${top.def}</defs>
  <path d="M140 560 L180 200 L620 200 L660 560Z" fill="url(#${top.id})"/>
  <path d="M140 560 L660 560 L650 590 L150 590Z" fill="#020617"/>
  <path d="M180 200 L620 200 L622 214 L178 214Z" fill="#fff" opacity=".12"/>
  ${fans}`;
}

function hub() {
  const b = lin("#cbd5e1", "#94a3b8");
  const ports = [
    `<rect x="250" y="356" width="56" height="26" rx="5" fill="#0f172a"/><rect x="258" y="363" width="40" height="8" fill="#64748b"/>`,
    `<rect x="320" y="356" width="56" height="26" rx="5" fill="#1d4ed8"/><rect x="328" y="363" width="40" height="8" fill="#93c5fd"/>`,
    `<rect x="390" y="356" width="56" height="26" rx="5" fill="#1d4ed8"/><rect x="398" y="363" width="40" height="8" fill="#93c5fd"/>`,
    `<rect x="460" y="356" width="56" height="26" rx="5" fill="#1d4ed8"/><rect x="468" y="363" width="40" height="8" fill="#93c5fd"/>`,
    `<rect x="530" y="360" width="40" height="18" rx="9" fill="#0f172a"/>`,
  ].join("");
  return `<defs>${b.def}</defs>
  <path d="M220 370 C140 370 130 470 200 500 C260 525 250 600 330 610" stroke="#334155" stroke-width="16" fill="none" stroke-linecap="round"/>
  <rect x="318" y="592" width="60" height="36" rx="10" fill="#475569"/><rect x="378" y="602" width="34" height="16" rx="8" fill="#94a3b8"/>
  <rect x="200" y="300" width="400" height="140" rx="40" fill="url(#${b.id})"/>
  <rect x="214" y="310" width="372" height="16" rx="8" fill="#fff" opacity=".4"/>
  ${ports}
  <rect x="250" y="400" width="70" height="10" rx="4" fill="#0f172a"/><rect x="340" y="400" width="50" height="10" rx="4" fill="#0f172a"/>
  <circle cx="560" cy="410" r="6" fill="#22c55e"/>`;
}

function charger() {
  const b = lin("#ffffff", "#e2e8f0");
  const s = lin("#f1f5f9", "#cbd5e1");
  return `<defs>${b.def}${s.def}</defs>
  <rect x="300" y="190" width="18" height="90" rx="6" fill="#94a3b8"/><rect x="380" y="190" width="18" height="90" rx="6" fill="#94a3b8"/>
  <path d="M250 270 L450 270 L520 230 L320 230Z" fill="url(#${s.id})"/>
  <path d="M450 270 L520 230 L520 520 L450 560Z" fill="url(#${s.id})"/>
  <rect x="250" y="270" width="200" height="290" rx="14" fill="url(#${b.id})" stroke="#e2e8f0" stroke-width="2"/>
  <rect x="300" y="330" width="100" height="24" rx="12" fill="#0f172a"/>
  <rect x="300" y="380" width="100" height="24" rx="12" fill="#0f172a"/>
  <rect x="295" y="430" width="110" height="34" rx="5" fill="#0f172a"/><rect x="305" y="440" width="90" height="10" fill="#475569"/>
  <text x="350" y="520" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="700" font-size="30" fill="#0d9488">65W</text>`;
}

function sleeve() {
  const b = lin("#0f766e", "#134e4a");
  return `<defs>${b.def}</defs>
  <rect x="150" y="230" width="500" height="360" rx="40" fill="url(#${b.id})"/>
  <rect x="166" y="246" width="468" height="328" rx="30" fill="none" stroke="#5eead4" stroke-width="3" stroke-dasharray="10 9" opacity=".7"/>
  <path d="M150 300 Q400 270 650 300" stroke="#042f2e" stroke-width="10" fill="none"/>
  <rect x="560" y="288" width="44" height="22" rx="6" fill="#cbd5e1"/><rect x="578" y="306" width="10" height="36" rx="4" fill="#94a3b8"/>
  <rect x="250" y="380" width="300" height="140" rx="20" fill="#115e59"/>
  <rect x="262" y="392" width="276" height="116" rx="14" fill="none" stroke="#5eead4" stroke-width="2" stroke-dasharray="8 8" opacity=".6"/>
  <path d="M170 250 Q260 236 330 240" stroke="#fff" stroke-opacity=".2" stroke-width="10" stroke-linecap="round" fill="none"/>`;
}

function stand() {
  const a = lin("#e2e8f0", "#94a3b8");
  return `<defs>${a.def}</defs>
  <path d="M250 600 L300 360 L330 360 L285 600Z" fill="url(#${a.id})"/>
  <path d="M520 600 L480 360 L510 360 L555 600Z" fill="url(#${a.id})"/>
  <rect x="230" y="590" width="340" height="20" rx="10" fill="#94a3b8"/>
  <path d="M200 380 L600 300 L612 318 L212 398Z" fill="#cbd5e1"/>
  <path d="M220 360 L590 286 L600 300 L230 374Z" fill="#475569"/>
  <path d="M235 352 L585 282 L540 120 L190 190Z" fill="#334155"/>
  <path d="M247 340 L572 276 L532 134 L203 200Z" fill="#38bdf8" opacity=".85"/>
  <path d="M203 200 L532 134 L420 160 L240 330Z" fill="#fff" opacity=".12"/>`;
}

// ── Storage ───────────────────────────────────────────────────────────────────
function nvme() {
  let chips = "";
  for (const x of [270, 380, 490]) chips += `<rect x="${x}" y="350" width="90" height="100" rx="6" fill="#0f172a"/><rect x="${x + 10}" y="360" width="70" height="80" rx="4" fill="#1e293b"/>`;
  return `<rect x="140" y="330" width="520" height="140" rx="10" fill="#15803d"/>
  <rect x="150" y="340" width="500" height="120" rx="6" fill="#166534"/>
  ${chips}
  <rect x="170" y="360" width="80" height="80" rx="6" fill="#0f172a"/>
  <rect x="610" y="350" width="40" height="100" fill="#ca8a04"/>
  ${Array.from({ length: 9 }, (_, i) => `<rect x="${616 + 0}" y="${356 + i * 10}" width="28" height="5" fill="#fde047"/>`).join("")}
  <circle cx="160" cy="400" r="16" fill="#fefce8"/><circle cx="160" cy="400" r="8" fill="#15803d"/>
  <rect x="270" y="455" width="310" height="10" rx="3" fill="#bbf7d0" opacity=".5"/>
  <text x="425" y="320" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="700" font-size="34" fill="#166534">1TB · Gen4</text>`;
}

function portableSsd() {
  const b = lin("#1e3a8a", "#172554");
  return `<defs>${b.def}</defs>
  <rect x="270" y="200" width="260" height="380" rx="44" fill="url(#${b.id})"/>
  <rect x="286" y="216" width="228" height="348" rx="34" fill="none" stroke="#60a5fa" stroke-width="3" opacity=".5"/>
  <rect x="370" y="568" width="60" height="14" rx="7" fill="#0f172a"/>
  <path d="M400 582 C400 630 470 640 520 620" stroke="#0f172a" stroke-width="12" fill="none" stroke-linecap="round"/>
  <text x="400" y="400" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="700" font-size="44" fill="#dbeafe">500GB</text>
  <text x="400" y="440" text-anchor="middle" font-family="Segoe UI, Arial" font-size="22" fill="#93c5fd">USB-C SSD</text>
  <circle cx="400" cy="520" r="6" fill="#38bdf8"/>
  <path d="M300 240 Q330 222 370 220" stroke="#fff" stroke-opacity=".25" stroke-width="8" stroke-linecap="round" fill="none"/>`;
}

function microSd() {
  return `<path d="M290 190 L470 190 L510 230 L510 260 L490 280 L510 300 L510 600 L290 600Z" fill="#0f172a"/>
  <path d="M302 300 L498 300 L498 588 L302 588Z" fill="#dc2626"/>
  ${Array.from({ length: 8 }, (_, i) => `<rect x="${306 + i * 22}" y="205" width="14" height="60" rx="3" fill="#eab308"/>`).join("")}
  <text x="400" y="420" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="800" font-size="78" fill="#fff">128</text>
  <text x="400" y="466" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="700" font-size="30" fill="#fecaca">GB · A2</text>
  <text x="400" y="550" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="700" font-size="28" fill="#fff">U3 · V30</text>
  <g transform="rotate(14 580 470)"><rect x="530" y="400" width="110" height="150" rx="14" fill="#cbd5e1"/><rect x="545" y="415" width="80" height="60" rx="6" fill="#64748b"/></g>`;
}

function hdd() {
  const b = lin("#334155", "#0f172a");
  return `<defs>${b.def}</defs>
  <rect x="230" y="200" width="340" height="400" rx="30" fill="url(#${b.id})"/>
  <rect x="230" y="470" width="340" height="40" fill="#f97316"/>
  <text x="400" y="360" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="800" font-size="70" fill="#f8fafc">2TB</text>
  <text x="400" y="404" text-anchor="middle" font-family="Segoe UI, Arial" font-size="24" fill="#94a3b8">USB 3.2</text>
  <circle cx="530" cy="560" r="7" fill="#22c55e"/>
  <path d="M260 230 Q300 212 350 210" stroke="#fff" stroke-opacity=".2" stroke-width="8" stroke-linecap="round" fill="none"/>`;
}

// ── Catalogue ─────────────────────────────────────────────────────────────────
const ART = {
  "mou-001": () => scene(mouse({ top: "#e2e8f0", bottom: "#94a3b8", wheel: "#475569" }), 200),
  "mou-002": () => scene(mouse({ top: "#334155", bottom: "#020617", wheel: "#ef4444", accent: "#a855f7", glow: "#a855f7", side: true }), 200),
  "mou-003": () => scene(mouse({ top: "#475569", bottom: "#1e293b", wheel: "#cbd5e1", side: true }), 200),
  "mou-004": () => scene(verticalMouse(), 190),
  "key-001": () => scene(keyboard({ frame: ["#1f2937", "#030712"], key: "#374151", keyTop: "#ef4444", accentKeys: ["0:0", "4:0", "4:14"], glow: "#ec4899" }), 330),
  "key-002": () => scene(keyboard({ cols: 12, rows: 5, w: 520, x: 140, frame: ["#ffffff", "#f1f5f9"], key: "#e2e8f0", keyTop: "#f472b6", accentKeys: ["0:0", "4:0"], round: true }), 300),
  "key-003": () => scene(keyboard({ cols: 14, rows: 6, w: 540, h: 250, x: 130, frame: ["#f8fafc", "#cbd5e1"], key: "#fef3c7", keyTop: "#2563eb", accentKeys: ["0:0", "5:0", "5:13", "2:13", "0:13"] }), 320),
  "key-004": () => scene(keyboard({ w: 450, x: 90, y: 320, cols: 14, frame: ["#334155", "#1e293b"], key: "#475569", keyTop: "#475569" }) + `<g transform="translate(470 262) scale(.45)">${mouse({ top: "#475569", bottom: "#1e293b", wheel: "#94a3b8" })}</g>`, 330),
  "aud-001": () => scene(overEar({ band: ["#d6d3d1", "#a8a29e"], cup: ["#e7e5e4", "#a8a29e"], cushion: "#78716c" }), 260),
  "aud-002": () => scene(overEar({ band: ["#3f3f46", "#18181b"], cup: ["#27272a", "#09090b"], cushion: "#3f3f46", accent: "#ef4444", mic: true }), 260),
  "aud-003": () => scene(earbudsCase(), 200),
  "aud-004": () => scene(wiredEarbuds(), 160),
  "mon-001": () => scene(monitor({ w: 460, h: 280, wallpaper: ["#0ea5e9", "#6366f1", "#e0f2fe"], stand: "#475569" }), 240),
  "mon-002": () => scene(monitor({ w: 540, h: 310, wallpaper: ["#7c3aed", "#db2777", "#f59e0b"], stand: "#dc2626", base: "#7f1d1d" }), 280),
  "mon-003": () => scene(monitor({ w: 620, h: 360, wallpaper: ["#f97316", "#ec4899", "#14b8a6"], stand: "#94a3b8", bezel: "#1e293b", base: "#64748b" }), 320),
  "acc-001": () => scene(coolingPad(), 320),
  "acc-002": () => scene(hub(), 260),
  "acc-003": () => scene(charger(), 170),
  "acc-004": () => scene(sleeve(), 300),
  "acc-005": () => scene(stand(), 240),
  "sto-001": () => scene(nvme(), 300),
  "sto-002": () => scene(portableSsd(), 180),
  "sto-003": () => scene(microSd(), 200),
  "sto-004": () => scene(hdd(), 210),
};

const args = process.argv.slice(2);
const force = args.includes("--force");
const wanted = args.filter((a) => a !== "--force").map((s) => s.toLowerCase());
const credits = `${OUT}/CREDITS.md`;
const photos = new Set(existsSync(credits) ? [...readFileSync(credits, "utf8").matchAll(/^\| `([a-z]+-\d+)\.jpg`/gm)].map((m) => m[1]) : []);
const skus = (wanted.length ? wanted : Object.keys(ART)).filter((sku) => {
  if (force || !photos.has(sku)) return true;
  console.log(`${sku}.jpg is a credited photo, skipped (use --force to redraw it)`);
  return false;
});
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: S, height: S } });
for (const sku of skus) {
  if (!ART[sku]) throw new Error(`No artwork for ${sku}`);
  await page.setContent(`<!doctype html><html><body style="margin:0">${ART[sku]()}</body></html>`);
  await page.locator("svg").screenshot({ path: `${OUT}/${sku}.jpg`, type: "jpeg", quality: 86 });
  console.log(`${sku}.jpg`);
}
await browser.close();
