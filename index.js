#!/usr/bin/env node
// Japan Sold Prices MCP server (stdio, zero dependencies).
// Env: JAPAN_PRICES_API_BASE_URL, JAPAN_PRICES_API_KEY, JAPAN_PRICES_MOCK=1
// Without a base URL (and without mock mode) price tools return a clear error
// instead of invented numbers. translate_keyword_en_ja works fully offline.
import readline from "node:readline";

const VERSION = "0.1.0";
const TRANSLATIONS = {"ichiban kuji": "一番くじ", "last one prize": "ラストワン賞", "prize figure": "プライズフィギュア", "scale figure": "スケールフィギュア", "nendoroid": "ねんどろいど", "figma": "figma", "acrylic stand": "アクリルスタンド", "acrylic keychain": "アクリルキーホルダー", "can badge": "缶バッジ", "trading card": "トレーディングカード", "pokemon card": "ポケモンカード", "one piece card": "ワンピースカード", "booster box": "ボックス", "unopened": "未開封", "sealed": "新品未開封", "used": "中古", "opened": "開封済み", "with box": "箱あり", "no box": "箱なし", "complete set": "コンプリートセット", "full set": "フルセット", "demon slayer": "鬼滅の刃", "jujutsu kaisen": "呪術廻戦", "my hero academia": "僕のヒーローアカデミア", "one piece": "ワンピース", "naruto": "ナルト", "dragon ball": "ドラゴンボール", "spy x family": "SPY×FAMILY", "chainsaw man": "チェンソーマン", "frieren": "葬送のフリーレン", "haikyuu": "ハイキュー!!", "blue lock": "ブルーロック", "genshin impact": "原神", "hololive": "ホロライブ", "hatsune miku": "初音ミク", "sanrio": "サンリオ", "chiikawa": "ちいかわ", "labubu": "ラブブ", "pop mart": "POP MART", "bandai": "バンダイ", "good smile company": "グッドスマイルカンパニー", "sega": "セガ", "taito": "タイトー", "kotobukiya": "コトブキヤ", "gundam": "ガンダム", "gunpla": "ガンプラ", "retro game": "レトロゲーム", "game boy": "ゲームボーイ", "sneakers": "スニーカー", "watch": "腕時計", "sold price": "落札価格", "sold out": "売り切れ", "auction": "オークション", "buy it now": "即決", "free shipping": "送料無料"};

const TOOLS = [
  { name: "search_sold_prices",
    description: "Search historical SOLD prices (落札/成約, not asking prices) on Yahoo! Japan Auctions and Mercari Japan by keyword. Use when the user asks what a specific collectible actually sold for in Japan. Prefer a Japanese keyword; call translate_keyword_en_ja first if the user only gave an English name. Always tell the user these are past sales, not current listings.",
    inputSchema: { type: "object", properties: {
      keyword: { type: "string", description: "Search keyword, ideally Japanese, e.g. '一番くじ ラストワン賞'" },
      days: { type: "integer", default: 90, minimum: 1, maximum: 365 } }, required: ["keyword"] } },
  { name: "price_stats",
    description: "Aggregate Japan sold-price statistics for a keyword: sample_size, median_jpy, p25_jpy, p75_jpy, trend_30d_pct, confidence. Use for pricing decisions instead of quoting a single sale. ALWAYS cite sample_size and confidence; if confidence is 'low', say the estimate is unreliable.",
    inputSchema: { type: "object", properties: {
      keyword: { type: "string", description: "Search keyword, ideally Japanese" } }, required: ["keyword"] } },
  { name: "fair_price_check",
    description: "Judge whether an asking price for a collectible is fair against recent Japan sold prices. Returns fair_band_jpy, verdict, sample_size, confidence. The band excludes international shipping, proxy fees and import tax — remind the user landed cost is higher.",
    inputSchema: { type: "object", properties: {
      item_name: { type: "string", description: "Item name; Japanese preferred" },
      asking_price_jpy: { type: "integer", minimum: 1 } }, required: ["item_name"] } },
  { name: "trending_collectibles",
    description: "Rank collectible categories by 30-day sold-price change in Japan. Use for 'what is heating up', NOT for pricing a specific item (use price_stats). Cite sample_size; small samples exaggerate trends.",
    inputSchema: { type: "object", properties: {
      category: { type: "string", description: "Optional, e.g. figures, ichiban_kuji, cards" } }, required: [] } },
  { name: "translate_keyword_en_ja",
    description: "Translate an English collectible term into Japanese marketplace search keywords, e.g. 'last one prize' -> ['ラストワン賞']. Free, offline. Use BEFORE the price tools whenever the user's term is not already Japanese.",
    inputSchema: { type: "object", properties: {
      term: { type: "string", description: "English term, e.g. 'nendoroid'" } }, required: ["term"] } },
];

class ToolError extends Error {}
const mockEnabled = () => process.env.JAPAN_PRICES_MOCK === "1";
function requireArg(args, key) {
  const v = args?.[key];
  if (v === undefined || v === null || (typeof v === "string" && !v.trim()))
    throw new ToolError(`missing required argument: ${key}`);
  return v;
}
function verdict(asking, band) {
  if (typeof asking !== "number" || !Array.isArray(band) || band.length !== 2) return "unknown";
  return asking < band[0] ? "below_fair" : asking > band[1] ? "above_fair" : "fair";
}
async function apiGet(path, params) {
  const base = (process.env.JAPAN_PRICES_API_BASE_URL || "").replace(/\/$/, "");
  if (!base) throw new ToolError(
    "Japan Sold-Price API is not configured: set JAPAN_PRICES_API_BASE_URL " +
    "(and JAPAN_PRICES_API_KEY), or JAPAN_PRICES_MOCK=1 for labelled demo data. " +
    "The hosted API is in private beta; translate_keyword_en_ja works offline.");
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null));
  const headers = { Accept: "application/json" };
  if (process.env.JAPAN_PRICES_API_KEY) headers["X-API-Key"] = process.env.JAPAN_PRICES_API_KEY;
  let resp;
  try { resp = await fetch(`${base}${path}?${qs}`, { headers }); }
  catch (e) { throw new ToolError(`API request failed for ${path}: ${e.message}`); }
  if (!resp.ok) throw new ToolError(`API returned HTTP ${resp.status} for ${path}`);
  return resp.json();
}
function mock(name, args) {
  const base = { mock: true, note: "demo data — not real market prices" };
  if (name === "search_sold_prices") return { ...base, keyword: args.keyword, days: args.days ?? 90,
    results: [{ title_ja: "（mock）一番くじ ラストワン賞", sold_price_jpy: 5480, platform: "yahoo_auctions" }], total: 1 };
  if (name === "price_stats") return { ...base, query: args.keyword, sample_size: 43, median_jpy: 5480,
    p25_jpy: 4200, p75_jpy: 6800, trend_30d_pct: 6.2, confidence: "high" };
  if (name === "fair_price_check") { const band = [4200, 6800];
    return { ...base, item_name: args.item_name, fair_band_jpy: band,
      verdict: verdict(args.asking_price_jpy, band), sample_size: 43, confidence: "high" }; }
  if (name === "trending_collectibles") return { ...base, category: args.category ?? null,
    items: [{ keyword: "一番くじ ラストワン賞", trend_30d_pct: 6.2, sample_size: 43 }] };
  throw new ToolError(`unknown tool ${name}`);
}
async function callTool(name, args = {}) {
  if (typeof args !== "object" || args === null) throw new ToolError("arguments must be an object");
  if (name === "translate_keyword_en_ja") {
    const term = String(requireArg(args, "term")).trim().toLowerCase();
    const hits = Object.entries(TRANSLATIONS).filter(([en]) => en === term || term.includes(en)).map(([, ja]) => ja);
    return { term, ja_keywords: hits, note: "offline mapping; empty = no mapping yet, do not invent one" };
  }
  if (mockEnabled()) {
    if (name === "search_sold_prices" || name === "price_stats") requireArg(args, "keyword");
    if (name === "fair_price_check") requireArg(args, "item_name");
    return mock(name, args);
  }
  if (name === "search_sold_prices") return apiGet("/search", { q: requireArg(args, "keyword"), days: args.days ?? 90 });
  if (name === "price_stats") return apiGet("/stats", { q: requireArg(args, "keyword"), days: args.days ?? 90 });
  if (name === "fair_price_check") {
    const data = await apiGet("/price-check", { q: requireArg(args, "item_name") });
    return { ...data, item_name: args.item_name, verdict: verdict(args.asking_price_jpy, data.fair_band_jpy),
      sample_size: data.stats?.sample_size ?? null, confidence: data.stats?.confidence ?? null,
      note: "band excludes international shipping, proxy fees and import tax" };
  }
  if (name === "trending_collectibles") return apiGet("/trending", { category: args.category });
  throw new ToolError(`unknown tool ${name}`);
}
async function handle(req) {
  const { method, id } = req;
  try {
    let result;
    if (method === "initialize") result = { protocolVersion: "2024-11-05", capabilities: { tools: {} },
      serverInfo: { name: "japan-sold-prices", version: VERSION } };
    else if (method === "ping") result = {};
    else if (method === "tools/list") result = { tools: TOOLS };
    else if (method === "tools/call") {
      const out = await callTool(req.params?.name ?? "", req.params?.arguments ?? {});
      result = { content: [{ type: "text", text: JSON.stringify(out) }], isError: false };
    }
    else if (method?.startsWith("notifications/")) return null;
    else return { jsonrpc: "2.0", id, error: { code: -32601, message: "method not found" } };
    return { jsonrpc: "2.0", id, result };
  } catch (e) {
    if (method === "tools/call")
      return { jsonrpc: "2.0", id, result: { content: [{ type: "text", text: e.message }], isError: true } };
    return { jsonrpc: "2.0", id, error: { code: -32602, message: e.message } };
  }
}
const rl = readline.createInterface({ input: process.stdin });
for await (const line of rl) {
  if (!line.trim()) continue;
  let req;
  try { req = JSON.parse(line); }
  catch { console.log(JSON.stringify({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } })); continue; }
  const resp = await handle(req);
  if (resp) console.log(JSON.stringify(resp));
}
