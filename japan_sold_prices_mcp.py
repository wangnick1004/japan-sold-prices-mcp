#!/usr/bin/env python3
"""Japan Sold Prices MCP server (stdio, zero dependencies).

Tools query the Japan Sold-Price API (project 17) over HTTP:
  JAPAN_PRICES_API_BASE_URL  e.g. https://api.example.com/v1
  JAPAN_PRICES_API_KEY       sent as X-API-Key
  JAPAN_PRICES_MOCK=1        explicit offline demo mode (results labelled mock)

Without a base URL (and without mock mode) price tools return a clear error
instead of invented numbers. translate_keyword_en_ja works fully offline.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

VERSION = "0.1.0"

TOOLS = [
    {"name": "search_sold_prices",
     "description": ("Search historical SOLD prices (落札/成約, not asking prices) on Yahoo! Japan "
                     "Auctions and Mercari Japan by keyword. Use when the user asks what a specific "
                     "collectible actually sold for in Japan. Prefer a Japanese keyword; call "
                     "translate_keyword_en_ja first if the user only gave an English name. "
                     "Always tell the user these are past sales, not current listings."),
     "inputSchema": {"type": "object", "properties": {
         "keyword": {"type": "string", "description": "Search keyword, ideally Japanese, e.g. '一番くじ ラストワン賞'"},
         "days": {"type": "integer", "default": 90, "minimum": 1, "maximum": 365}},
         "required": ["keyword"]}},
    {"name": "price_stats",
     "description": ("Aggregate Japan sold-price statistics for a keyword: sample_size, median_jpy, "
                     "p25_jpy, p75_jpy, trend_30d_pct, confidence. Use for pricing decisions instead "
                     "of quoting a single sale. ALWAYS cite sample_size and confidence; if confidence "
                     "is 'low', say the estimate is unreliable."),
     "inputSchema": {"type": "object", "properties": {
         "keyword": {"type": "string", "description": "Search keyword, ideally Japanese"}},
         "required": ["keyword"]}},
    {"name": "fair_price_check",
     "description": ("Judge whether an asking price for a collectible is fair against recent Japan "
                     "sold prices. Returns fair_band_jpy, verdict, sample_size, confidence. The band "
                     "excludes international shipping, proxy fees and import tax — remind the user "
                     "landed cost is higher."),
     "inputSchema": {"type": "object", "properties": {
         "item_name": {"type": "string", "description": "Item name; Japanese preferred"},
         "asking_price_jpy": {"type": "integer", "minimum": 1}},
         "required": ["item_name"]}},
    {"name": "trending_collectibles",
     "description": ("Rank collectible categories by 30-day sold-price change in Japan. Use for "
                     "'what is heating up', NOT for pricing a specific item (use price_stats). "
                     "Cite sample_size; small samples exaggerate trends."),
     "inputSchema": {"type": "object", "properties": {
         "category": {"type": "string", "description": "Optional, e.g. figures, ichiban_kuji, cards"}},
         "required": []}},
    {"name": "translate_keyword_en_ja",
     "description": ("Translate an English collectible term into Japanese marketplace search "
                     "keywords, e.g. 'last one prize' -> ['ラストワン賞']. Free, offline. Use BEFORE "
                     "the price tools whenever the user's term is not already Japanese."),
     "inputSchema": {"type": "object", "properties": {
         "term": {"type": "string", "description": "English term, e.g. 'nendoroid'"}},
         "required": ["term"]}},
]

TRANSLATIONS = {
    "ichiban kuji": "一番くじ",
    "last one prize": "ラストワン賞",
    "prize figure": "プライズフィギュア",
    "scale figure": "スケールフィギュア",
    "nendoroid": "ねんどろいど",
    "figma": "figma",
    "acrylic stand": "アクリルスタンド",
    "acrylic keychain": "アクリルキーホルダー",
    "can badge": "缶バッジ",
    "trading card": "トレーディングカード",
    "pokemon card": "ポケモンカード",
    "one piece card": "ワンピースカード",
    "booster box": "ボックス",
    "unopened": "未開封",
    "sealed": "新品未開封",
    "used": "中古",
    "opened": "開封済み",
    "with box": "箱あり",
    "no box": "箱なし",
    "complete set": "コンプリートセット",
    "full set": "フルセット",
    "demon slayer": "鬼滅の刃",
    "jujutsu kaisen": "呪術廻戦",
    "my hero academia": "僕のヒーローアカデミア",
    "one piece": "ワンピース",
    "naruto": "ナルト",
    "dragon ball": "ドラゴンボール",
    "spy x family": "SPY×FAMILY",
    "chainsaw man": "チェンソーマン",
    "frieren": "葬送のフリーレン",
    "haikyuu": "ハイキュー!!",
    "blue lock": "ブルーロック",
    "genshin impact": "原神",
    "hololive": "ホロライブ",
    "hatsune miku": "初音ミク",
    "sanrio": "サンリオ",
    "chiikawa": "ちいかわ",
    "labubu": "ラブブ",
    "pop mart": "POP MART",
    "bandai": "バンダイ",
    "good smile company": "グッドスマイルカンパニー",
    "sega": "セガ",
    "taito": "タイトー",
    "kotobukiya": "コトブキヤ",
    "gundam": "ガンダム",
    "gunpla": "ガンプラ",
    "retro game": "レトロゲーム",
    "game boy": "ゲームボーイ",
    "sneakers": "スニーカー",
    "watch": "腕時計",
    "sold price": "落札価格",
    "sold out": "売り切れ",
    "auction": "オークション",
    "buy it now": "即決",
    "free shipping": "送料無料"
}


class ToolError(Exception):
    pass


def _mock_enabled():
    return os.environ.get("JAPAN_PRICES_MOCK") == "1"


def _api_get(path, params):
    base = os.environ.get("JAPAN_PRICES_API_BASE_URL", "").rstrip("/")
    if not base:
        raise ToolError(
            "Japan Sold-Price API is not configured: set JAPAN_PRICES_API_BASE_URL "
            "(and JAPAN_PRICES_API_KEY), or JAPAN_PRICES_MOCK=1 for labelled demo data. "
            "The hosted API is in private beta; translate_keyword_en_ja works offline.")
    url = base + path + "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    key = os.environ.get("JAPAN_PRICES_API_KEY")
    if key:
        req.add_header("X-API-Key", key)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ToolError(f"API returned HTTP {e.code} for {path}") from e
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise ToolError(f"API request failed for {path}: {e}") from e


def _mock(name, args):
    base = {"mock": True, "note": "demo data — not real market prices"}
    if name == "search_sold_prices":
        return {**base, "keyword": args.get("keyword"), "days": args.get("days", 90),
                "results": [{"title_ja": "（mock）一番くじ ラストワン賞", "sold_price_jpy": 5480,
                             "platform": "yahoo_auctions"}], "total": 1}
    if name == "price_stats":
        return {**base, "query": args.get("keyword"), "sample_size": 43, "median_jpy": 5480,
                "p25_jpy": 4200, "p75_jpy": 6800, "trend_30d_pct": 6.2, "confidence": "high"}
    if name == "fair_price_check":
        band = [4200, 6800]
        return {**base, "item_name": args.get("item_name"), "fair_band_jpy": band,
                "verdict": _verdict(args.get("asking_price_jpy"), band),
                "sample_size": 43, "confidence": "high"}
    if name == "trending_collectibles":
        return {**base, "category": args.get("category"),
                "items": [{"keyword": "一番くじ ラストワン賞", "trend_30d_pct": 6.2, "sample_size": 43}]}
    raise ToolError(f"unknown tool {name}")


def _verdict(asking, band):
    if not isinstance(asking, (int, float)) or not band or len(band) != 2:
        return "unknown"
    return "below_fair" if asking < band[0] else "above_fair" if asking > band[1] else "fair"


def _require(args, key):
    v = args.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        raise ToolError(f"missing required argument: {key}")
    return v


def call_tool(name, args):
    if not isinstance(args, dict):
        raise ToolError("arguments must be an object")
    if name == "translate_keyword_en_ja":
        term = _require(args, "term").strip().lower()
        hits = [ja for en, ja in TRANSLATIONS.items() if en == term or en in term]
        return {"term": term, "ja_keywords": hits,
                "note": "offline mapping; empty = no mapping yet, do not invent one"}
    if _mock_enabled():
        # validate required args even in mock mode
        if name in ("search_sold_prices", "price_stats"):
            _require(args, "keyword")
        if name == "fair_price_check":
            _require(args, "item_name")
        return _mock(name, args)
    if name == "search_sold_prices":
        return _api_get("/search", {"q": _require(args, "keyword"), "days": args.get("days", 90)})
    if name == "price_stats":
        return _api_get("/stats", {"q": _require(args, "keyword"), "days": args.get("days", 90)})
    if name == "fair_price_check":
        data = _api_get("/price-check", {"q": _require(args, "item_name")})
        band = data.get("fair_band_jpy")
        stats = data.get("stats") or {}
        return {**data, "item_name": args["item_name"],
                "verdict": _verdict(args.get("asking_price_jpy"), band),
                "sample_size": stats.get("sample_size"), "confidence": stats.get("confidence"),
                "note": "band excludes international shipping, proxy fees and import tax"}
    if name == "trending_collectibles":
        return _api_get("/trending", {"category": args.get("category")})
    raise ToolError(f"unknown tool {name}")


def handle(req):
    method, rid = req.get("method"), req.get("id")
    try:
        if method == "initialize":
            result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "japan-sold-prices", "version": VERSION}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            p = req.get("params", {})
            out = call_tool(p.get("name", ""), p.get("arguments", {}))
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                      "isError": False}
        elif method and method.startswith("notifications/"):
            return None
        else:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}}
    except ToolError as e:
        if method == "tools/call":
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": str(e)}], "isError": True}}
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(e)}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            print(json.dumps({"jsonrpc": "2.0", "id": None,
                              "error": {"code": -32700, "message": "parse error"}}), flush=True)
            continue
        resp = handle(req)
        if resp:
            print(json.dumps(resp, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
