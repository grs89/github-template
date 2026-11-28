#!/usr/bin/env node
"use strict";

const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");
const os = require("os");
const { applyTheme } = require("./apply_theme.js");

// ── TEMA VISUAL ───────────────────────────────────────────────────────────────
const THEME = {
  name: "Esmeralda IDP-GRS",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B2420", lt1: "FFFFFF", dk2: "0B3D2E", lt2: "EEF5F1",
    accent1: "0F6B4F", accent2: "F2B705", accent3: "2E9A6E", accent4: "C0392B",
    accent5: "5E6F68", accent6: "D3E4DB", hlink: "0F6B4F", folHlink: "0B3D2E",
  },
};
const H = THEME.colors;

// ── CONFIG ────────────────────────────────────────────────────────────────────
const WIKI_DIR = process.env.WIKI_SOURCE_DIR || "01-wiki";
const PROJECT_NAME = process.env.CI_PROJECT_NAME || "Proyecto";
const OUT_DIR = "assets/presentacion";
const MAX_SLIDES = 18;

function extractTitle() {
  for (const f of ["01-wiki/Home.md", "README.md", "readme.md"]) {
    if (!fs.existsSync(f)) continue;
    const m = fs.readFileSync(f, "utf8").match(/^#\s+(.+)$/m);
    if (m) return m[1].replace(/<[^>]+>/g, "").trim();
  }
  return process.env.CI_PROJECT_TITLE || PROJECT_NAME;
}
const PROJECT_TITLE = extractTitle();

// ── MARKDOWN PARSER ───────────────────────────────────────────────────────────
function cleanInline(text) {
  return text
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*]+)\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .trim();
}

function parseMarkdown(filepath) {
  if (!fs.existsSync(filepath)) return [];
  const lines = fs.readFileSync(filepath, "utf8").split("\n");
  const slides = [];
  let current = null;
  let inCode = false, codeLines = [], codeLang = "";
  let inTable = false, tableRows = [];
  let fileTitle = path.basename(filepath, ".md").replace(/-/g, " ");

  for (const rawLine of lines) {
    const stripped = rawLine.trim();
    if (stripped.startsWith("<!--") || stripped.endsWith("-->")) continue;

    if (stripped.startsWith("```")) {
      if (inCode) {
        if (current) current.items.push({
          type: codeLang === "mermaid" ? "mermaid" : "code",
          lang: codeLang, text: codeLines.join("\n"),
        });
        inCode = false; codeLines = []; codeLang = "";
      } else {
        inCode = true; codeLang = stripped.slice(3).trim().toLowerCase();
      }
      continue;
    }
    if (inCode) { codeLines.push(rawLine.trimEnd()); continue; }

    let m;
    if ((m = stripped.match(/^#\s+(.+)$/)))  { fileTitle = cleanInline(m[1]); continue; }
    if ((m = stripped.match(/^##\s+(.+)$/))) {
      if (current?.items.length) slides.push(current);
      current = { title: cleanInline(m[1]), items: [], section: fileTitle };
      inTable = false; tableRows = [];
      continue;
    }
    if (!current) continue;

    if ((m = stripped.match(/^[-*+]\s+(.+)$/))) {
      inTable = false;
      current.items.push({ type: "bullet", text: cleanInline(m[1]) });
      continue;
    }
    if (stripped.startsWith("|")) {
      if (/^\|[\s:|-]+\|$/.test(stripped)) continue;
      const cells = stripped.split("|").slice(1, -1).map(c => cleanInline(c));
      if (!inTable) { inTable = true; tableRows = [cells]; }
      else tableRows.push(cells);
      current.items = current.items.filter(x => x.type !== "table");
      current.items.push({ type: "table", rows: tableRows });
      continue;
    }
    if (stripped) { inTable = false; current.items.push({ type: "paragraph", text: cleanInline(stripped) }); }
  }
  if (current?.items.length) slides.push(current);
  return slides;
}

// ── PPTX ──────────────────────────────────────────────────────────────────────
async function buildPptx(specs, moduleCount, outPath) {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = PROJECT_TITLE;
  pres.author = PROJECT_NAME;

  const C = pres.SchemeColor;
  const contentCount = specs.filter(s => s.type === "content").length;

  // ── Masters ──
  pres.defineSlideMaster({
    title: "PORTADA",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.9, w: 7.2, h: 2.4, fontSize: 40, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body",  type: "body",  x: 0.8, y: 4.55, w: 7.0, h: 1.3, fontSize: 18, color: C.accent6, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENIDO",
    background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.28, w: 12.1, h: 0.9, fontSize: 28, bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } },
      { line: { x: 0.6, y: 1.22, w: 12.13, h: 0, line: { color: H.accent6, width: 1 } } },
      { text: { text: PROJECT_TITLE, options: { x: 0.6, y: 7.05, w: 9, h: 0.25, fontSize: 9, color: C.accent5, margin: 0 } } },
    ],
    slideNumber: { x: 12.1, y: 7.05, w: 0.62, h: 0.25, fontSize: 9, color: H.accent5, align: "right" },
  });
  pres.defineSlideMaster({
    title: "CIERRE",
    background: { color: C.text2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.1, w: 11.7, h: 1.2, fontSize: 40, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body",  type: "body",  x: 0.8, y: 2.35, w: 11.7, h: 0.6,  fontSize: 18, color: C.accent6, valign: "top", margin: 0 }, text: "" } },
    ],
  });

  // ── KPI cards (portada y cierre) ──
  const kpiFills = [H.accent1, H.accent2, H.accent3, H.accent6];
  const kpis = [
    [String(moduleCount), "Módulos Wiki"],
    [String(contentCount), "Capítulos"],
    ["Auto", "Generación"],
    ["V2", "Formato Wiki"],
  ];
  function addKpis(sl) {
    kpis.forEach(([n, l], i) => {
      const kx = 1.2 + i * 2.75, ky = 5.05;
      sl.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: kx, y: ky, w: 2.4, h: 1.1, rectRadius: 0.08, fill: { color: H.lt2 }, line: { color: H.accent6, width: 1 } });
      sl.addText(n, { x: kx, y: ky + 0.1, w: 2.4, h: 0.5, fontSize: 28, bold: true, color: kpiFills[i], align: "center", isTextBox: true, margin: 0 });
      sl.addText(l, { x: kx, y: ky + 0.72, w: 2.4, h: 0.25, fontSize: 9,  bold: true, color: H.accent5, align: "center", isTextBox: true, margin: 0 });
    });
  }

  // ── Portada ──
  pres.addSection({ title: "Portada" });
  let sl = pres.addSlide({ masterName: "PORTADA" });
  sl.addText(PROJECT_TITLE, { placeholder: "title" });
  sl.addText(`${PROJECT_NAME} · Documentación Oficial del Proyecto`, { placeholder: "body" });
  addKpis(sl);

  // ── Diapositivas de contenido ──
  for (const spec of specs) {
    sl = pres.addSlide({ masterName: "CONTENIDO" });
    sl.addText(spec.title, { placeholder: "title" });

    if (spec.type === "section") {
      sl.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 1.0, y: 2.3, w: 11.33, h: 2.9, rectRadius: 0.1, fill: { color: H.lt2 }, line: { color: H.accent1, width: 2 } });
      sl.addText("SECCIÓN DE LA WIKI", { x: 1.5, y: 2.7,  w: 10.33, h: 0.4,  fontSize: 12, bold: true, color: H.accent1, align: "center", isTextBox: true, margin: 0 });
      sl.addText(spec.title,           { x: 1.5, y: 3.3,  w: 10.33, h: 1.5,  fontSize: 32, bold: true, color: H.dk2,    align: "center", isTextBox: true, margin: 0 });
      continue;
    }

    // Etiqueta de sección
    sl.addText(spec.section.toUpperCase(), { x: 0.6, y: 0.13, w: 4.0, h: 0.22, fontSize: 9, bold: true, color: H.accent1, charSpacing: 0.5, isTextBox: true, margin: 0 });

    const firstPara = spec.items.find(x => x.type === "paragraph");
    const rest = firstPara ? spec.items.filter(x => x !== firstPara) : spec.items;
    const desc = firstPara ? firstPara.text.slice(0, 160) : "";
    if (desc) sl.addText(desc, { x: 0.6, y: 1.3, w: 12.13, h: 0.35, fontSize: 11, color: H.accent5, isTextBox: true, margin: 0 });

    const cy = desc ? 1.75 : 1.45;
    const ch = 6.85 - cy;

    const mermaids = rest.filter(x => x.type === "mermaid");
    const codes    = rest.filter(x => x.type === "code");
    const tables   = rest.filter(x => x.type === "table");
    const bullets  = rest.filter(x => x.type === "bullet");
    const paras    = rest.filter(x => x.type === "paragraph");

    if (mermaids.length) {
      const tmp = path.join(os.tmpdir(), `mmd_${Date.now()}`);
      const mmdIn = `${tmp}.mmd`, mmdOut = `${tmp}.png`;
      try {
        fs.writeFileSync(mmdIn, mermaids[0].text);
        const args = ["-i", mmdIn, "-o", mmdOut, "-b", "transparent"];
        if (fs.existsSync("puppeteer-config.json")) args.push("-p", "puppeteer-config.json");
        // spawnSync con array de args evita inyección de shell
        const r = spawnSync("mmdc", args, { encoding: "utf8" });
        if (r.status !== 0 || !fs.existsSync(mmdOut)) throw new Error(r.stderr || "mmdc returned non-zero");
        sl.addImage({ path: mmdOut, x: 1.5, y: cy, h: ch, sizing: { type: "contain", w: 10.33, h: ch } });
      } catch (e) {
        sl.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: cy, w: 12.13, h: ch, rectRadius: 0.1, fill: { color: H.lt2 }, line: { color: H.accent4, width: 1 } });
        sl.addText(`[Error Mermaid]\n${e.message}`, { x: 0.8, y: cy + 0.2, w: 11.73, h: ch - 0.4, fontSize: 10, color: H.accent4, isTextBox: true, margin: 0 });
      } finally {
        if (fs.existsSync(mmdIn)) fs.unlinkSync(mmdIn);
        // mmdOut lo lee pptxgenjs de forma asíncrona; no borrar aquí
      }

    } else if (codes.length) {
      const codeText = codes[0].text.split("\n").slice(0, 18).join("\n");
      sl.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: cy, w: 12.13, h: ch, rectRadius: 0.1, fill: { color: H.lt2 }, line: { color: H.dk2, width: 1 } });
      sl.addText(codeText, { x: 0.8, y: cy + 0.15, w: 11.73, h: ch - 0.3, fontSize: 9.5, fontFace: "Courier New", color: H.accent1, isTextBox: true, margin: 0 });

    } else if (tables.length) {
      const rows = tables[0].rows.slice(0, 6);
      const colCount = rows[0]?.length || 1;
      const tableData = rows.map((row, ri) =>
        row.map((cell, ci) => ({
          text: cell,
          options: {
            bold: ri === 0 || ci === 0,
            color: ri === 0 ? H.dk2 : H.dk1,
            fill: { color: ri === 0 ? H.accent6 : (ri % 2 ? H.lt2 : H.lt1) },
            fontSize: 11, margin: 4,
          },
        }))
      );
      sl.addTable(tableData, { x: 0.6, y: cy, w: 12.13, colW: Array(colCount).fill(12.13 / colCount), border: { color: H.accent6, pt: 1 } });

    } else {
      const all = [...bullets.map(b => b.text), ...paras.map(p => p.text)].slice(0, 10);
      if (!all.length) continue;
      const mkRuns = (arr) => arr.map((t, i) => ({ text: t, options: { bullet: { type: "bullet" }, breakLine: i < arr.length - 1, paraSpaceAfter: 8 } }));

      if (all.length > 5) {
        const mid = Math.ceil(all.length / 2);
        sl.addText(mkRuns(all.slice(0, mid)),  { x: 0.6, y: cy, w: 5.8,  h: ch, fontSize: 13, color: H.dk1, isTextBox: true, margin: 0 });
        sl.addText(mkRuns(all.slice(mid)),      { x: 7.0, y: cy, w: 5.73, h: ch, fontSize: 13, color: H.dk1, isTextBox: true, margin: 0 });
      } else {
        sl.addText(mkRuns(all), { x: 0.6, y: cy, w: 12.13, h: ch, fontSize: 14, color: H.dk1, isTextBox: true, margin: 0 });
      }
    }
  }

  // ── Cierre ──
  pres.addSection({ title: "Cierre" });
  sl = pres.addSlide({ masterName: "CIERRE" });
  sl.addText("Fin de la Documentación", { placeholder: "title" });
  sl.addText("Esta presentación se reconstruye automáticamente tras cada commit en la Wiki.", { placeholder: "body" });
  addKpis(sl);

  await pres.writeFile({ fileName: outPath });
}

// ── HTML ──────────────────────────────────────────────────────────────────────
function escHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const HTML_HEAD = `<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>__PROJECT_TITLE__ — Wiki Presentación</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@9.4.3/dist/mermaid.min.js"></script>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;900&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{--primary:#0F6B4F;--secondary:#2E9A6E;--accent:#F2B705;--danger:#C0392B;--bg:#0B3D2E;--bg2:#112E22;--bg3:#1A3D2E;--text:#FFFFFF;--muted:#9EC4B0;--border:#1F5040;--code-bg:#0B3D2E}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Inter',sans-serif;background:var(--bg);color:var(--text);overflow:hidden;height:100vh;width:100vw}
.slides{width:100%;height:100%;position:relative}
.slide{position:absolute;inset:0;overflow:hidden;transform:translateX(100%);transition:transform 0.4s cubic-bezier(0.4,0,0.2,1);display:flex;flex-direction:column}
.slide.active{transform:translateX(0);z-index:10}
.nav{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);z-index:100;display:flex;align-items:center;gap:14px;background:rgba(11,61,46,.92);backdrop-filter:blur(20px);border:1px solid var(--border);border-radius:50px;padding:10px 22px}
.nav button{background:none;border:none;color:var(--muted);cursor:pointer;font-size:18px;width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;transition:all .2s}
.nav button:hover{background:var(--primary);color:#fff}
#slide-counter{font-size:13px;color:var(--muted);font-weight:600;min-width:55px;text-align:center}
.nav-dots{display:flex;gap:5px;flex-wrap:wrap;max-width:240px;justify-content:center}
.dot{width:6px;height:6px;border-radius:50%;background:var(--border);cursor:pointer;transition:all .2s}
.dot.active{background:var(--primary);transform:scale(1.5)}
.tag{display:inline-block;padding:4px 12px;border-radius:20px;font-size:11px;font-weight:700;letter-spacing:.5px;text-transform:uppercase;background:rgba(15,107,79,.25);color:#6EE7B7;border:1px solid rgba(15,107,79,.35)}
.card{background:rgba(255,255,255,.04);border:1px solid var(--border);border-radius:14px;padding:20px;transition:all .3s}
.card:hover{border-color:rgba(15,107,79,.4)}
.grid-2{display:grid;grid-template-columns:1fr 1fr;gap:24px;width:100%;margin-top:20px}
.si{padding:44px 60px;flex:1;overflow-y:auto;scrollbar-width:none}
.si::-webkit-scrollbar{display:none}
.sh{margin-bottom:28px}
.sh h1{font-size:32px;font-weight:900;line-height:1.15;margin-bottom:8px}
.sh p{color:var(--muted);font-size:15px;max-width:850px;line-height:1.6}
.fl{list-style:none;display:flex;flex-direction:column;gap:12px;margin-top:20px}
.fl li{display:flex;align-items:flex-start;gap:11px;font-size:15px;line-height:1.6;color:var(--muted)}
.fl li span:first-child{color:var(--primary);flex-shrink:0}
.fl li strong{color:var(--text)}
.snd{position:fixed;top:24px;right:36px;font-size:12px;color:var(--muted);font-family:'JetBrains Mono',monospace;font-weight:600;letter-spacing:1px}
.ctag{position:fixed;top:24px;left:36px;font-size:12px;color:var(--muted);font-weight:600;display:flex;align-items:center;gap:8px}
.dl{width:8px;height:8px;background:var(--secondary);border-radius:50%;animation:blink 2s ease-in-out infinite}
@keyframes blink{0%,100%{opacity:1}50%{opacity:.2}}
.kh{position:fixed;top:24px;left:50%;transform:translateX(-50%);font-size:11px;color:var(--muted);background:rgba(11,61,46,.8);border:1px solid var(--border);border-radius:8px;padding:4px 12px;display:flex;gap:8px;align-items:center}
.kb{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.15);border-radius:4px;padding:1px 6px;font-family:'JetBrains Mono',monospace;font-size:10px}
.meta{display:flex;gap:22px;justify-content:center;flex-wrap:wrap;margin-top:36px}
.mi{display:flex;flex-direction:column;align-items:center;gap:4px;background:var(--bg3);border:1px solid var(--border);padding:14px 28px;border-radius:12px;min-width:180px}
.mn{font-size:32px;font-weight:900;color:var(--accent)}
.ml{font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase}
.section-card{background:var(--bg3);border:2px solid var(--primary);border-radius:18px;padding:48px;max-width:700px;width:100%;margin:0 auto;text-align:center}
.section-card h2{font-size:38px;font-weight:900;color:var(--text);margin-top:14px;line-height:1.2}
.code-container{background:var(--code-bg);border:1px solid var(--border);border-radius:14px;padding:24px;margin-top:20px;overflow-x:auto;max-height:420px}
.code-container pre{font-family:'JetBrains Mono',monospace;font-size:13px;line-height:1.6;color:var(--muted)}
.mermaid{background:var(--code-bg);border:1px solid var(--border);border-radius:14px;padding:24px;margin-top:20px;display:flex;justify-content:center;width:100%;max-height:420px;overflow:auto}
table{width:100%;border-collapse:collapse;font-size:14px;margin-top:20px;border:1px solid var(--border);border-radius:12px;overflow:hidden}
th{background:rgba(15,107,79,.2);color:#6EE7B7;font-weight:700;text-transform:uppercase;font-size:12px;letter-spacing:.5px;padding:14px 18px;text-align:left;border-bottom:1px solid var(--border)}
td{padding:12px 18px;border-bottom:1px solid var(--border);color:var(--muted)}
td:first-child{color:var(--text);font-weight:600;width:30%}
tr:last-child td{border-bottom:none}
tr:hover td{background:rgba(15,107,79,.06)}
#s1{background:radial-gradient(ellipse at 30% 40%,rgba(15,107,79,.3) 0%,transparent 60%),radial-gradient(ellipse at 75% 70%,rgba(46,154,110,.15) 0%,transparent 50%),var(--bg);justify-content:center;align-items:center;text-align:center;padding:60px}
#s1 h1{font-size:52px;font-weight:900;line-height:1;margin-bottom:14px}
#s1 .sub{font-size:18px;color:var(--muted);margin-bottom:12px;line-height:1.6}
.sect-div{justify-content:center;align-items:center;padding:60px}
#s_last{background:radial-gradient(ellipse at 25% 50%,rgba(15,107,79,.3) 0%,transparent 60%),radial-gradient(ellipse at 80% 30%,rgba(242,183,5,.1) 0%,transparent 50%),var(--bg);flex:1;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:60px}
#s_last h1{font-size:52px;font-weight:900;line-height:1;margin-bottom:14px}
#s_last .sub{font-size:18px;color:var(--muted);margin-bottom:36px;line-height:1.6}
</style>
</head>
<body>
<div class="ctag"><div class="dl"></div>__PROJECT_TITLE__</div>
<div class="kh"><kbd class="kb">←</kbd><kbd class="kb">→</kbd> Navegar · <kbd class="kb">F</kbd> Pantalla Completa</div>
<div class="snd" id="snd">01 / 01</div>
<div class="slides">
`;

const HTML_FOOT = `</div>
<div class="nav">
  <button onclick="prev()">←</button>
  <div class="nav-dots" id="dots"></div>
  <span id="slide-counter">1 / 1</span>
  <button onclick="next()">→</button>
</div>
<script>
try {
  mermaid.initialize({ startOnLoad: false, theme: "dark", themeVariables: { primaryColor: "#0F6B4F", primaryTextColor: "#FFFFFF", lineColor: "#9EC4B0", background: "#0B3D2E", mainBkg: "#1A3D2E", fontSize: "12px" } });
} catch(e) { console.error("mermaid init:", e); }

const slides = document.querySelectorAll(".slide");
const dotsC = document.getElementById("dots");
const counter = document.getElementById("slide-counter");
const snd = document.getElementById("snd");
let cur = 0;
const T = slides.length;

slides.forEach((_, i) => {
  const d = document.createElement("div");
  d.className = "dot" + (i === 0 ? " active" : "");
  d.onclick = () => go(i);
  dotsC.appendChild(d);
});

const rendered = new Set();
function go(n) {
  if (!T) return;
  slides[cur].classList.remove("active");
  dotsC.children[cur]?.classList.remove("active");
  cur = (n + T) % T;
  slides[cur].classList.add("active");
  dotsC.children[cur]?.classList.add("active");
  counter.textContent = (cur + 1) + " / " + T;
  snd.textContent = String(cur + 1).padStart(2, "0") + " / " + T;
  if (!rendered.has(cur)) {
    const mm = slides[cur].querySelectorAll(".mermaid");
    if (mm.length) setTimeout(() => { try { mermaid.init(undefined, mm); } catch(e) { console.error(e); } }, 50);
    rendered.add(cur);
  }
}
go(0);
function next() { go(cur + 1); }
function prev() { go(cur - 1); }
document.addEventListener("keydown", e => {
  if (e.key === "ArrowRight" || e.key === " ") next();
  if (e.key === "ArrowLeft") prev();
  if (e.key === "f" || e.key === "F") document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
});
</script>
</body>
</html>
`;

function htmlCover(spec, totalSlides) {
  return `
<div class="slide active" id="s1">
  <h1>${escHtml(PROJECT_TITLE)}<br><span style="font-size:32px;color:var(--muted)">Documentación Oficial</span></h1>
  <p class="sub">${escHtml(PROJECT_NAME)} · Wiki-to-PPTX Portal</p>
  <p style="color:var(--muted);font-size:14px;">Presentación interactiva autogenerada a partir de los documentos técnicos del proyecto</p>
  <div class="meta">
    <div class="mi"><span class="mn">${escHtml(spec.moduleCount)}</span><span class="ml">Módulos Wiki</span></div>
    <div class="mi"><span class="mn">${totalSlides - 2}</span><span class="ml">Capítulos</span></div>
    <div class="mi"><span class="mn">Auto</span><span class="ml">Generación</span></div>
    <div class="mi"><span class="mn">V2</span><span class="ml">Formato Wiki</span></div>
  </div>
</div>`;
}

function htmlClose(spec, totalSlides) {
  return `
<div class="slide" id="s_last">
  <h1><span style="color:var(--accent)">Fin de la Documentación</span></h1>
  <p class="sub">¡Gracias por leer!</p>
  <p style="color:var(--muted);font-size:14px;max-width:550px;line-height:1.6;margin:0 auto 30px;">Esta presentación se reconstruye automáticamente tras cada commit en la Wiki.</p>
  <div class="meta">
    <div class="mi"><span class="mn">${escHtml(spec.moduleCount)}</span><span class="ml">Módulos Wiki</span></div>
    <div class="mi"><span class="mn">${totalSlides - 2}</span><span class="ml">Capítulos</span></div>
    <div class="mi"><span class="mn">Auto</span><span class="ml">Generación</span></div>
    <div class="mi"><span class="mn">V2</span><span class="ml">Formato Wiki</span></div>
  </div>
</div>`;
}

function htmlSlide(spec, idx) {
  if (spec.type === "section") {
    return `
<div class="slide" id="s${idx}">
  <div class="si sect-div">
    <div class="section-card">
      <h2 style="font-size:13px;text-transform:uppercase;letter-spacing:1px;color:var(--primary);margin:0;">Sección de la Wiki</h2>
      <h2>${escHtml(spec.title)}</h2>
    </div>
  </div>
</div>`;
  }

  const items = spec.items;
  const firstPara = items.find(x => x.type === "paragraph");
  const rest = firstPara ? items.filter(x => x !== firstPara) : items;
  const desc = firstPara ? firstPara.text.slice(0, 160) : "";

  const bullets  = rest.filter(x => x.type === "bullet");
  const mermaids = rest.filter(x => x.type === "mermaid");
  const codes    = rest.filter(x => x.type === "code");
  const tables   = rest.filter(x => x.type === "table");
  const paras    = rest.filter(x => x.type === "paragraph");

  let content = "";

  if (mermaids.length) {
    content = `<div class="mermaid">\n${escHtml(mermaids[0].text)}\n</div>`;
  } else if (codes.length) {
    content = `<div class="code-container"><pre><code>${escHtml(codes[0].text)}</code></pre></div>`;
  } else if (tables.length) {
    const rows = tables[0].rows;
    let tbl = "<table>\n";
    rows.forEach((row, ri) => {
      if (ri === 0) {
        tbl += "  <thead><tr>" + row.map(c => `<th>${escHtml(c)}</th>`).join("") + "</tr></thead>\n  <tbody>\n";
      } else {
        tbl += "    <tr>" + row.map(c => `<td>${escHtml(c)}</td>`).join("") + "</tr>\n";
      }
    });
    tbl += "  </tbody>\n</table>";
    content = tbl;
  } else {
    const all = [...bullets.map(b => b.text), ...paras.map(p => p.text)];
    if (all.length > 5) {
      const mid = Math.ceil(all.length / 2);
      const col = (arr) => `<ul class="fl">${arr.map(t => `<li><span>•</span><strong>${escHtml(t)}</strong></li>`).join("\n")}</ul>`;
      content = `<div class="grid-2">${col(all.slice(0, mid))}${col(all.slice(mid))}</div>`;
    } else if (all.length) {
      content = `<ul class="fl">${all.map(t => `<li><span>•</span><strong>${escHtml(t)}</strong></li>`).join("\n")}</ul>`;
    }
  }

  return `
<div class="slide" id="s${idx}">
  <div class="si">
    <div class="sh">
      <span class="tag">${escHtml(spec.section)}</span>
      <h1 style="margin-top:8px;">${escHtml(spec.title)}</h1>
      ${desc ? `<p>${escHtml(desc)}</p>` : ""}
    </div>
    ${content}
  </div>
</div>`;
}

function buildHtml(specs, moduleCount, outPath) {
  const total = specs.length + 2;
  const coverSpec = { moduleCount: String(moduleCount) };
  let html = HTML_HEAD.replaceAll("__PROJECT_TITLE__", escHtml(PROJECT_TITLE));
  html += htmlCover(coverSpec, total);
  specs.forEach((spec, i) => { html += htmlSlide(spec, i + 2); });
  html += htmlClose(coverSpec, total);
  html += HTML_FOOT;
  fs.writeFileSync(outPath, html, "utf8");
}

// ── MAIN ──────────────────────────────────────────────────────────────────────
async function main() {
  console.log("🚀 Iniciando generación Wiki → PPTX + HTML...");

  // Escanear wiki
  let documents = [];
  if (fs.existsSync(WIKI_DIR)) {
    const all = fs.readdirSync(WIKI_DIR).filter(f => f.endsWith(".md"));
    const home = all.find(f => f.toLowerCase() === "home.md");
    const rest = all.filter(f => f.toLowerCase() !== "home.md").sort();
    documents = home ? [home, ...rest] : rest;
  } else {
    console.warn(`⚠️  Directorio wiki '${WIKI_DIR}' no encontrado.`);
  }

  // Parsear y construir specs
  const allSpecs = [];
  let moduleCount = 0;

  for (const doc of documents) {
    const filepath = path.join(WIKI_DIR, doc);
    const slides = parseMarkdown(filepath);
    if (!slides.length) continue;
    moduleCount++;
    const sectionName = slides[0].section;
    allSpecs.push({ type: "section", title: sectionName });
    for (const s of slides) allSpecs.push({ type: "content", title: s.title, section: s.section, items: s.items });
  }

  if (allSpecs.length > MAX_SLIDES) {
    console.log(`✂️  Truncando de ${allSpecs.length} a ${MAX_SLIDES} diapositivas.`);
    allSpecs.splice(MAX_SLIDES);
  }

  fs.mkdirSync(OUT_DIR, { recursive: true });

  const pptxPath = path.join(OUT_DIR, `Wiki_${PROJECT_NAME}.pptx`);
  const htmlPath = path.join(OUT_DIR, `Wiki_${PROJECT_NAME}.html`);

  // PPTX
  await buildPptx(allSpecs, moduleCount, pptxPath);
  await applyTheme(pptxPath, THEME);
  console.log(`   PPTX → ${pptxPath}`);

  // HTML
  buildHtml(allSpecs, moduleCount, htmlPath);
  console.log(`   HTML → ${htmlPath}`);

  console.log(`✅ Completado. Total diapositivas: ${allSpecs.length + 2}`);
}

main().catch(e => { console.error("❌", e.message); process.exit(1); });
