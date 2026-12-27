# Japan Sold Prices MCP Server

mcp-name: io.github.wangnick1004/japan-sold-prices

Ask your AI agent what a collectible **actually sold for in Japan** — historical
sold prices （落札/成約） from Yahoo! Japan Auctions and Mercari Japan, not asking prices.

> 「幫我查這隻公仔在日本賣多少」
> "What did the Frieren last-one prize sell for in Japan? Is ¥9,000 fair?"

## Status — read this first

Early release (v0.1.0). The hosted Japan Sold-Price API behind the price tools
is in **private beta** and not yet public. Until it opens:

- `translate_keyword_en_ja` works fully offline (55 EN→JA collectible terms).
- Price tools need `JAPAN_PRICES_API_BASE_URL` + `JAPAN_PRICES_API_KEY`
  (beta access), or `JAPAN_PRICES_MOCK=1` for clearly labelled demo data.
- Without either, price tools return an explanatory error — never invented numbers.

## Tools

| Tool | What it does |
|---|---|
| `search_sold_prices(keyword, days=90)` | Completed-sale listings for a keyword |
| `price_stats(keyword)` | Median, p25/p75, 30-day trend, sample size, confidence |
| `fair_price_check(item_name, asking_price_jpy?)` | Fair price band + verdict on an asking price |
| `trending_collectibles(category?)` | Categories ranked by 30-day sold-price change |
| `translate_keyword_en_ja(term)` | English term → Japanese marketplace search keywords (free, offline) |

Every stats response includes `sample_size` and `confidence`; tool descriptions
instruct agents to cite them and flag low-confidence estimates. Price bands
exclude international shipping, proxy fees and import tax.

## Install

### npm (Node ≥ 18)
```bash
npx -y japan-sold-prices-mcp
```

### PyPI (Python ≥ 3.10)
```bash
pip install japan-sold-prices-mcp
japan-sold-prices-mcp
# or: uvx japan-sold-prices-mcp
```

### Claude Desktop
```json
{
  "mcpServers": {
    "japan-sold-prices": {
      "command": "npx",
      "args": ["-y", "japan-sold-prices-mcp"],
      "env": {
        "JAPAN_PRICES_API_BASE_URL": "https://<beta-api-host>/v1",
        "JAPAN_PRICES_API_KEY": "<your-key>"
      }
    }
  }
}
```

### Cursor
Same `mcpServers` block in `.cursor/mcp.json` (stdio transport).

### Demo mode (no key, labelled mock data)
```bash
JAPAN_PRICES_MOCK=1 npx -y japan-sold-prices-mcp
```

## Notes

- Sold prices are historical facts about past transactions; they do not
  guarantee future prices. Not financial advice.
- This server only looks up prices. It cannot buy, bid, or authenticate items.
- MIT licensed client; the data API is a separate hosted service.
