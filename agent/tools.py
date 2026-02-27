"""
tools.py — all 5 tools covering every column from both boards
"""

import json
import os
from agent.monday_client import MondayClient
from agent.normalizer import parse_deals, parse_work_orders, group_by, fmt_inr

TOOLS = [
    {
        "name": "get_board_summary",
        "description": "Get metadata for both Monday.com boards: item counts and column structure.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_deals_data",
        "description": (
            "Fetch and aggregate deal pipeline data from Monday.com. "
            "Returns totals and breakdowns by status (Open/Won/Dead/On Hold), sector, stage, probability. "
            "Use for pipeline health, win rates, sector performance, revenue forecasting, summary stats."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filter_sector":  {"type": "string", "description": "e.g. Renewables, Mining, Railways, Powerline, Construction"},
                "filter_status":  {"type": "string", "description": "Open | Won | Dead | On Hold"},
                "filter_stage":   {"type": "string", "description": "Stage substring e.g. Negotiation, Proposal, Lead"},
            },
            "required": [],
        },
    },
    {
        "name": "search_deals",
        "description": (
            "Search and list individual deal records with ALL their fields: "
            "Deal Name, Owner code, Client Code, Deal Status, Close Date, "
            "Closure Probability, Masked Deal value, Tentative Close Date, "
            "Deal Stage, Product deal, Sector/service, Created Date. "
            "Use this for ANY question about specific deals, deal names, "
            "a particular deal's details, or listing deals with filters. "
            "Examples: 'what is Naruto deal status', 'show deals in Renewables', "
            "'which deals are on hold', 'list all open deals'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "search_name":   {"type": "string", "description": "Search by deal name e.g. Naruto, Sasuke"},
                "filter_status": {"type": "string", "description": "Open | Won | Dead | On Hold"},
                "filter_sector": {"type": "string", "description": "e.g. Renewables, Mining, Railways"},
                "filter_stage":  {"type": "string", "description": "Stage substring"},
                "filter_owner":  {"type": "string", "description": "e.g. OWNER_001"},
                "limit":         {"type": "integer", "description": "Max records to return, default 50"},
            },
            "required": [],
        },
    },
    {
        "name": "get_work_orders_data",
        "description": (
            "Fetch work order data: contract values, billing, collections, AR, execution status. "
            "Covers all WO fields: Serial #, Customer, Sector, Nature of Work, Type of Work, "
            "Execution Status, Document Type, PO date, Start/End dates, Invoice details, "
            "Amount (Excl/Incl GST), Billed Value, Collected Amount, Amount Receivable, "
            "AR Priority, Quantities, Billing/Collection Status. "
            "Use for revenue recognition, billing health, AR, collections analysis."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filter_sector":      {"type": "string"},
                "filter_exec_status": {"type": "string", "description": "e.g. Completed, In Progress, Not Started"},
                "search_name":        {"type": "string", "description": "Search by WO name"},
            },
            "required": [],
        },
    },
    {
        "name": "get_top_deals",
        "description": (
            "Get top N deals ranked by value. Use for 'biggest deals', 'highest value deals', "
            "'top deals in Mining' type questions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "n":             {"type": "integer", "description": "Number of deals, default 10"},
                "filter_status": {"type": "string"},
                "filter_sector": {"type": "string"},
            },
            "required": [],
        },
    },
]


def _client():
    key = os.environ.get("MONDAY_API_KEY", "")
    if not key:
        raise EnvironmentError("MONDAY_API_KEY not set")
    return MondayClient(key)

def _deals_board_id():
    bid = os.environ.get("MONDAY_DEALS_BOARD_ID", "")
    if not bid:
        raise EnvironmentError("MONDAY_DEALS_BOARD_ID not set")
    return bid

def _wo_board_id():
    bid = os.environ.get("MONDAY_WO_BOARD_ID", "")
    if not bid:
        raise EnvironmentError("MONDAY_WO_BOARD_ID not set")
    return bid


def execute_tool(tool_name: str, tool_input: dict) -> tuple[str, str]:
    c = _client()

    if tool_name == "get_board_summary":
        trace = f"📡 GET boards/{_deals_board_id()} + boards/{_wo_board_id()} metadata"
        deals_info = c.get_board_info(_deals_board_id())
        wo_info    = c.get_board_info(_wo_board_id())
        result = {
            "deals_board":       {"id": deals_info.get("id"), "name": deals_info.get("name"),
                                  "items_count": deals_info.get("items_count"),
                                  "columns": [col["title"] for col in deals_info.get("columns", [])]},
            "work_orders_board": {"id": wo_info.get("id"), "name": wo_info.get("name"),
                                  "items_count": wo_info.get("items_count"),
                                  "columns": [col["title"] for col in wo_info.get("columns", [])]},
        }
        return json.dumps(result), trace

    elif tool_name == "get_deals_data":
        filters = []
        if tool_input.get("filter_sector"): filters.append(f"sector={tool_input['filter_sector']}")
        if tool_input.get("filter_status"): filters.append(f"status={tool_input['filter_status']}")
        if tool_input.get("filter_stage"):  filters.append(f"stage~{tool_input['filter_stage']}")
        trace = f"📡 GET boards/{_deals_board_id()}/items (live)" + (f"  |  {', '.join(filters)}" if filters else "")

        raw = c.get_board_items(_deals_board_id())
        deals, quality = parse_deals(raw)

        if tool_input.get("filter_sector"):
            fs = tool_input["filter_sector"].lower()
            deals = [d for d in deals if fs in d["sector"].lower()]
        if tool_input.get("filter_status"):
            fs = tool_input["filter_status"].lower()
            deals = [d for d in deals if fs in d["status"].lower()]
        if tool_input.get("filter_stage"):
            fs = tool_input["filter_stage"].lower()
            deals = [d for d in deals if fs in d["stage"].lower()]

        total_value = sum(d["value"] for d in deals if d["value"] is not None)
        result = {
            "total_records":   len(deals),
            "total_value_fmt": fmt_inr(total_value),
            "total_value_inr": total_value,
            "by_status":       group_by(deals, "status"),
            "by_sector":       group_by(deals, "sector"),
            "by_stage":        group_by(deals, "stage"),
            "by_probability":  group_by(deals, "probability"),
            "data_quality":    quality,
        }
        return json.dumps(result, default=str), trace

    elif tool_name == "search_deals":
        filters = []
        if tool_input.get("search_name"):   filters.append(f"name~{tool_input['search_name']}")
        if tool_input.get("filter_sector"): filters.append(f"sector={tool_input['filter_sector']}")
        if tool_input.get("filter_status"): filters.append(f"status={tool_input['filter_status']}")
        if tool_input.get("filter_stage"):  filters.append(f"stage~{tool_input['filter_stage']}")
        if tool_input.get("filter_owner"):  filters.append(f"owner={tool_input['filter_owner']}")
        trace = f"📡 GET boards/{_deals_board_id()}/items (live)" + (f"  |  {', '.join(filters)}" if filters else "")

        raw = c.get_board_items(_deals_board_id())
        deals, quality = parse_deals(raw)

        # Apply all filters
        if tool_input.get("search_name"):
            sn = tool_input["search_name"].lower()
            deals = [d for d in deals if sn in d["name"].lower()]
        if tool_input.get("filter_status"):
            fs = tool_input["filter_status"].lower()
            deals = [d for d in deals if fs in d["status"].lower()]
        if tool_input.get("filter_sector"):
            fs = tool_input["filter_sector"].lower()
            deals = [d for d in deals if fs in d["sector"].lower()]
        if tool_input.get("filter_stage"):
            fs = tool_input["filter_stage"].lower()
            deals = [d for d in deals if fs in d["stage"].lower()]
        if tool_input.get("filter_owner"):
            fo = tool_input["filter_owner"].lower()
            deals = [d for d in deals if fo in d["owner"].lower()]

        limit = tool_input.get("limit", 50)
        result = {
            "total_matched": len(deals),
            "showing":       min(len(deals), limit),
            "records": [
                {
                    "name":            d["name"],
                    "status":          d["status"],
                    "stage":           d["stage"],
                    "sector":          d["sector"],
                    "value":           d["value_fmt"],
                    "owner":           d["owner"],
                    "client":          d["client"],
                    "probability":     d["probability"],
                    "product":         d["product"],
                    "close_date":      d["close_date"],
                    "tentative_close": d["tentative_close"],
                    "created":         d["created"],
                }
                for d in deals[:limit]
            ],
            "data_quality": quality,
        }
        return json.dumps(result, default=str), trace

    elif tool_name == "get_work_orders_data":
        filters = []
        if tool_input.get("filter_sector"):      filters.append(f"sector={tool_input['filter_sector']}")
        if tool_input.get("filter_exec_status"): filters.append(f"exec_status={tool_input['filter_exec_status']}")
        if tool_input.get("search_name"):        filters.append(f"name~{tool_input['search_name']}")
        trace = f"📡 GET boards/{_wo_board_id()}/items (live)" + (f"  |  {', '.join(filters)}" if filters else "")

        raw = c.get_board_items(_wo_board_id())
        wos, quality = parse_work_orders(raw)

        if tool_input.get("filter_sector"):
            fs = tool_input["filter_sector"].lower()
            wos = [w for w in wos if fs in w["sector"].lower()]
        if tool_input.get("filter_exec_status"):
            fs = tool_input["filter_exec_status"].lower()
            wos = [w for w in wos if fs in w["exec_status"].lower()]
        if tool_input.get("search_name"):
            sn = tool_input["search_name"].lower()
            wos = [w for w in wos if sn in w["name"].lower()]

        total_contract  = sum(w["amount_excl"] for w in wos if w["amount_excl"] is not None)
        total_billed    = sum(w["billed_excl"]  for w in wos if w["billed_excl"]  is not None)
        total_collected = sum(w["collected"]    for w in wos if w["collected"]    is not None)
        total_receivable= sum(w["receivable"]   for w in wos if w["receivable"]   is not None)
        coll_rate = (total_collected / (total_billed * 1.18) * 100) if total_billed else 0

        result = {
            "total_records": len(wos),
            "financials": {
                "contract_value":   fmt_inr(total_contract),
                "total_billed":     fmt_inr(total_billed),
                "total_collected":  fmt_inr(total_collected),
                "total_receivable": fmt_inr(total_receivable),
                "collection_rate":  f"{round(coll_rate, 1)}%",
            },
            "by_sector":             group_by(wos, "sector", "amount_excl"),
            "by_exec_status":        group_by(wos, "exec_status", "amount_excl"),
            "by_billing_status":     group_by(wos, "billing_status", "amount_excl"),
            "by_collection_status":  group_by(wos, "collection_status", "amount_excl"),
            "by_document_type":      group_by(wos, "document_type", "amount_excl"),
            "data_quality":          quality,
            "sample_records":        wos[:5],
        }
        return json.dumps(result, default=str), trace

    elif tool_name == "get_top_deals":
        n = tool_input.get("n", 10)
        trace = f"📡 GET boards/{_deals_board_id()}/items (live)  |  top-{n} by value"
        raw = c.get_board_items(_deals_board_id())
        deals, _ = parse_deals(raw)

        if tool_input.get("filter_status"):
            fs = tool_input["filter_status"].lower()
            deals = [d for d in deals if fs in d["status"].lower()]
        if tool_input.get("filter_sector"):
            fs = tool_input["filter_sector"].lower()
            deals = [d for d in deals if fs in d["sector"].lower()]

        top = sorted([d for d in deals if d["value"] is not None], key=lambda x: -x["value"])[:n]
        result = {
            "total_filtered": len(deals),
            "top_deals": [
                {
                    "rank":        i + 1,
                    "name":        d["name"],
                    "sector":      d["sector"],
                    "status":      d["status"],
                    "stage":       d["stage"],
                    "value":       d["value_fmt"],
                    "owner":       d["owner"],
                    "client":      d["client"],
                    "probability": d["probability"],
                    "product":     d["product"],
                }
                for i, d in enumerate(top)
            ],
        }
        return json.dumps(result, default=str), trace

    else:
        raise ValueError(f"Unknown tool: {tool_name!r}")