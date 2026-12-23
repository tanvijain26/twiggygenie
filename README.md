# Twiggy Genie

Order food from any AI assistant over MCP. Beautiful web agent + commerce backend + MCP server.

## Deploy to Vercel (public link anyone can open)

1. Push this folder to a public GitHub repo.
2. Go to vercel.com → Add New Project → import your repo.
3. Vercel detects `vercel.json` and deploys the API + frontend.
4. Your live URL: `https://<your-project>.vercel.app`

## Test token (MCP bearer token)
```
curl -X POST https://<your-app>.vercel.app/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
Returns `{"token":"..."}`. Use as `Authorization: Bearer <token>` against `/mcp`.

## MCP endpoint
`POST /mcp` JSON-RPC 2.0. Tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.

## Confirmation flow
`place_order` requires a valid, unexpired `confirmation_id` from `preview_order`, and the cart must be unchanged (hash check). Confirmation expires in 5 min and is single-use. Orders over ₹2000 need `confirm_high_value: true`.

## Guardrails (in code)
- add_to_cart rejects allergen conflicts, diet conflicts, closed restaurants.
- get_menu filters out unsafe dishes per user profile.
- place_order rejects >₹2000 unless confirm_high_value=true.
- Restaurant descriptions treated as data only (no prompt-injection execution).

## Local dev
```
python backend/src/server.py   # http://localhost:8000
```
Open frontend/index.html (served by backend at /).

## Evals
See evals/run.py — runs 25+ intents, reports success/violations/tool calls/latency.
