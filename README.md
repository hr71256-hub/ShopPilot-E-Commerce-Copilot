# ShopPilot — AI E-commerce Business Copilot

ShopPilot gives store operators one place to manage inventory, explore sales, and ask questions in plain English. The catalog combines exact SKU lookup, keyword ranking, and local BGE embeddings. FastAPI applies price and stock constraints to live inventory, and Pandas computes sales totals from the orders ledger. Common stock and sales questions compile locally into a validated query plan. Gemini Flash-Lite interprets broader wording, OR conditions, and conversational follow-ups. Python executes the plan and formats the resulting records and totals.

## Run the demo

From the ShopPilot directory with Python 3.12:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [ShopPilot](http://127.0.0.1:8000) and click **AI Copilot**. The first semantic query downloads the public embedding model. Later searches run locally using cached weights. If the model cannot load, matching uses catalog keywords and descriptions. The dashboard's Chart.js charts use a CDN.

For the full conversational query planner, copy `.env.example` to `.env` and supply your own `GOOGLE_API_KEY`. Keep `.env` private. Local catalog discovery, supported stock and sales queries, and the dashboard work with an empty key. Questions requiring language-model interpretation show an explicit retry message when the provider is unavailable.

## Recruiter walkthrough

| Ask ShopPilot | What to look for |
| --- | --- |
| Find something to tune out train noise | The catalog returns noise-cancelling headphones and earbuds even though the query names neither. |
| Which lightweight commuter bags under ₹2,000 have fewer than 5 units left, and how many did each sell from 2026-11-01 to 2026-11-30? | Product matches are filtered by live stock and price. Units sold come from the chosen dates in the ledger. |
| What is the current stock of PROD-039? | An exact SKU lookup returns City Crossbody Sling. |
| What were my top 3 products last month? | The copilot ranks products by units sold for the requested calendar window. |
| How many products sold on the latest day? | The answer shows the latest date available in the sales ledger. |
| Which products should I restock first? | The copilot lists low and out-of-stock items with their reorder levels and sales velocity. |
| Which products are out of stock and have high demand? | Matches stockouts against the top quarter of the full catalog by units sold in the latest recorded seven days, including ties. |

The demo ships with **45 fictional products and 1,845 sales records** dated August 16 through December 20, 2026. It includes stockouts, low-stock items, overstock, and a promotion in late November. If the current calendar month has moved beyond the sample data, ask for an explicit range, such as **“What were my top 3 products from 2026-11-01 to 2026-11-30?”**

Use the Inventory tab to create or edit a product, change stock and price, and import CSV data. Product descriptions are searchable and can be edited. The chat answers questions and guides operators to the Inventory tab for manual changes. Catalog and order changes are persisted in `backend/data/`.

## Project map

- `backend/services/catalog_search.py` handles catalog retrieval.
- `backend/services/query_engine.py` validates and executes structured queries, including AND/OR conditions, date windows, ranking, and aggregation.
- `backend/services/local_query.py` compiles supported questions locally and sends unrecognized conditions to the language planner.
- `backend/services/analytics.py` computes report totals and inventory metrics.
- `backend/services/ai_copilot.py` connects the chat API to the query engine.
- `frontend/` contains the dashboard, inventory, and copilot views.
- [API docs](http://127.0.0.1:8000/docs) expose the app's endpoints while it is running.

## Query behavior and verification

The app interprets low demand as the bottom quarter of the store by units sold in the latest recorded seven days, including ties. High demand uses the top quarter. Explicit sales periods use that period's volume for these thresholds. Rising or falling demand compares the latest recorded seven days with the preceding seven days. Each filtered answer displays the applied conditions and dates.

Search uses BGE embeddings, exact SKU lookup, keyword overlap, and cosine similarity. Descriptive embeddings are cached in SQLite at `.cache/catalog_vectors.sqlite3`. Changed descriptions get new embeddings, while stock and sales come from current records on every request. Search quality remains approximate. New catalogs should be evaluated with representative queries.

The chat sends the last three exchanges for follow-up interpretation. Clear Chat clears that context. Unsupported requests, such as customer ratings absent from the data, receive an explanation. Provider overload or an invalid query plan produces a retry message.

`QUERY_MODEL` defaults to `gemini-3.5-flash-lite`; `GEMINI_MODEL` supplies the secondary provider model. Common locally compiled queries do not depend on either provider.

Run regression checks with `python -m unittest discover -s tests -v`. The checks cover combined stock and demand filters, OR, exclusions, boundary values, calendar sales totals, empty scopes, current-stock refresh, and input validation.
