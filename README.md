# Monday.com Business Intelligence Agent

> Makes live Monday.com API calls per query. No caching. Full tool-call traces visible in the UI.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  Streamlit Frontend (app.py)             │
│  • Conversational chat UI with streaming responses       │
│  • Live tool-call trace panel (green monospace)          │
│  • Quick-query sidebar + connected board IDs in sidebar  │
└───────────────────┬─────────────────────────────────────┘
                    │
┌───────────────────▼─────────────────────────────────────┐
│              BIAgent — Agentic Loop (bi_agent.py)        │
│  • google/gemini-2.5-flash via OpenRouter                │
│  • OpenAI-compatible function-calling format             │
│  • Loops until finish_reason != "tool_calls"             │
│  • Yields trace / token / done events to UI              │
└──┬──────────────┬────────────────┬──────────────────────┘
   │              │                │
┌──▼────┐   ┌────▼──────┐   ┌─────▼──────────┐
│tools  │   │normalizer │   │MondayClient    │
│.py    │──▶│.py        │   │.py             │
│5 tools│   │SECTOR_MAP │   │GraphQL v2      │
│defined│   │fmt_inr    │   │live calls      │
│       │   │_get()     │   │no cache        │
└───────┘   └───────────┘   └────────────────┘
```

## Tech Stack

| Component | Choice | Rationale |
|-----------|--------|-----------|
| **UI** | Streamlit ≥ 1.35 | Python-native, streaming support |
| **AI Model** | `google/gemini-2.5-flash` | Fast, tool-calling capable |
| **LLM API** | OpenRouter (`openrouter.ai/api/v1`) | OpenAI-compatible, flexible model switching |
| **Monday.com** | Direct GraphQL API v2 | Live calls, no SDK, transparent traces |
| **HTTP** | httpx ≥ 0.27 | Used for both OpenRouter + Monday.com calls |
| **Data** | pandas + openpyxl | Excel ingestion for one-time board setup |
| **Config** | python-dotenv | 12-factor app pattern |

---

## Quick Start

### 1. Clone and install

```bash
git clone <repo>
cd bi-agent
pip install -r requirements.txt
```

### 2. Set up Monday.com boards (one time)

Place your Excel files in `data/`:
```bash
data/Deal_funnel_Data.xlsx
data/Work_Order_Tracker_Data.xlsx
```

Run the board importer:
```bash
MONDAY_API_KEY=your_monday_token python scripts/setup_monday.py
```

The script creates both boards and prints:
```
MONDAY_DEALS_BOARD_ID=5026892026
MONDAY_WO_BOARD_ID=5026892031
```

### 3. Configure environment

Create `.env` in the project root:
```env
OPENROUTER_API_KEY=sk-or-...
MONDAY_API_KEY=your_monday_v2_token
MONDAY_DEALS_BOARD_ID=5026892026
MONDAY_WO_BOARD_ID=5026892031
```

### 4. Run

```bash
streamlit run app.py
# or
python -m streamlit run app.py
```

Open http://localhost:8501

---

## Deployment (Streamlit Cloud)

1. Push to GitHub (including `.streamlit/config.toml`)
2. Go to [share.streamlit.io](https://share.streamlit.io) → New app
3. Set the same 4 secrets in the Streamlit dashboard
4. Deploy — no build step needed

### Dockerfile

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
HEALTHCHECK CMD curl --fail http://localhost:8501/_stcore/health || exit 1
CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
```

---

## Project Structure

```
bi-agent/
├── app.py                    ← Streamlit UI + streaming chat loop
├── requirements.txt
├── Dockerfile
├── debug_columns.py          ← Diagnostic: prints board schema + sample row
├── agent/
│   ├── __init__.py
│   ├── bi_agent.py           ← Agentic loop (OpenRouter / gemini-2.5-flash)
│   ├── tools.py              ← 5 tool definitions + live Monday.com execution
│   ├── monday_client.py      ← GraphQL v2 client (30s timeout, no cache)
│   └── normalizer.py         ← SECTOR_MAP, number/sector parsing, fmt_inr
├── scripts/
│   └── setup_monday.py       ← One-time: creates boards + imports from Excel
├── data/
│   ├── Deal_funnel_Data.xlsx
│   └── Work_Order_Tracker_Data.xlsx
└── .streamlit/
    └── config.toml           ← Dark theme config
```

---

## Tools Available to the Agent

| Tool | Board | Returns |
|------|-------|---------|
| `get_board_summary` | Both | Item counts, column schema |
| `get_deals_data` | Deals | Aggregated stats by status / sector / stage / probability |
| `search_deals` | Deals | Individual deal records with all fields, multi-filter |
| `get_work_orders_data` | Work Orders | Financials, AR, billing/collection breakdown |
| `get_top_deals` | Deals | Top N deals ranked by deal value |

### Tool Input Parameters

| Tool | Parameters |
|------|-----------|
| `get_deals_data` | `filter_sector`, `filter_status`, `filter_stage` |
| `search_deals` | `search_name`, `filter_status`, `filter_sector`, `filter_stage`, `filter_owner`, `limit` |
| `get_work_orders_data` | `filter_sector`, `filter_exec_status`, `search_name` |
| `get_top_deals` | `n`, `filter_status`, `filter_sector` |

---

## Data Handling

### Deal fields parsed (`Deal_funnel_Data.xlsx`)

`Deal Name`, `Owner code`, `Client Code`, `Deal Status` (Open / Won / Dead / On Hold),
`Close Date (A)`, `Closure Probability` (High / Medium / Low), `Masked Deal value`,
`Tentative Close Date`, `Deal Stage` (A = Lead Generated → Project Completed),
`Product deal`, `Sector/service`, `Created Date`

### Work Order fields parsed (`Work_Order_Tracker_Data.xlsx`)

`Deal name masked`, `Customer Name Code`, `Serial #`, `Nature of Work`,
`Last executed month`, `Execution Status`, `Data Delivery Date`, `Date of PO/LOI`,
`Document Type`, `Probable Start Date`, `Probable End Date`, `BD/KAM Personnel code`,
`Sector`, `Type of Work`, `Skylark software platform flag`, `Last invoice date`,
`Latest invoice no.`, `Amount (Excl/Incl GST)`, `Billed Value (Excl/Incl GST)`,
`Collected Amount (Incl GST)`, `Amount to be billed (Excl/Incl GST)`,
`Amount Receivable`, `AR Priority account`, `Quantity by Ops`, `Quantities as per PO`,
`Quantity billed (till date)`, `Balance in quantity`, `Invoice Status`,
`Expected Billing Month`, `Actual Billing Month`, `Actual Collection Month`,
`WO Status (billed)`, `Collection status`, `Collection Date`, `Billing Status`

### Messy data addressed

| Issue | Solution |
|-------|----------|
| Header rows leaked as items | `is_header_row()` filters known sentinel names |
| Inconsistent sectors (`"renewable"`, `"Renewables"`) | `SECTOR_MAP` → canonical name |
| Missing deal values | Counted, skipped in sums, reported in `data_quality` |
| Mixed number formats (`"₹2,64,398.08"`) | `normalize_number()` strips ₹/$/, parses float |
| Case inconsistencies | `.lower()` comparison throughout all filter logic |
| Multiple column name variants | `_get(item, *keys)` tries all known aliases |
| Work Order file shifted headers | Re-parsed with `row[0]` as real header row |

### Data quality report

Every agent response includes a `data_quality` dict:
```json
{
  "total_raw": 348,
  "skipped_headers": 2,
  "missing_value": 47,
  "missing_sector": 3,
  "parsed": 346
}
```
The agent surfaces relevant caveats using ⚠️ and always shows available data regardless of gaps.

---

## Sample Queries

```
"How's our overall pipeline looking?"
"What's the Renewables sector performance?"
"Show top 10 open deals by value"
"How healthy is our AR and collections?"
"Compare Mining vs Railways pipeline"
"Which deals are in negotiation stage?"
"What's our win rate by sector?"
"Full business health summary"
"What is the Naruto deal status?"
"Show all open deals owned by OWNER_001"
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENROUTER_API_KEY` | ✅ | OpenRouter API key (calls `google/gemini-2.5-flash`) |
| `MONDAY_API_KEY` | ✅ | Monday.com personal API token (v2) |
| `MONDAY_DEALS_BOARD_ID` | ✅ | Output from `scripts/setup_monday.py` |
| `MONDAY_WO_BOARD_ID` | ✅ | Output from `scripts/setup_monday.py` |

---

## Utility Scripts

### `debug_columns.py`
Prints the full column schema and a sample row for both boards. Useful to verify Monday.com column mapping before running the agent.
```bash
python debug_columns.py
```

### `scripts/setup_monday.py`
Creates both boards on Monday.com and imports all data from the Excel files. Run once before starting the agent.
```bash
MONDAY_API_KEY=<key> python scripts/setup_monday.py
```
