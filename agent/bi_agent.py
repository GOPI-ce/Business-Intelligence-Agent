"""
bi_agent.py
Agentic loop using OpenRouter's OpenAI-compatible API.
"""

import os
import json
from typing import Generator

import httpx

from agent.tools import TOOLS, execute_tool

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "google/gemini-2.5-flash"

SYSTEM_PROMPT = """You are a Business Intelligence agent for a drone/geospatial survey services company.
You answer founder-level questions using live data from two Monday.com boards.

AVAILABLE DATA:
Deals Board: Deal Name, Owner code, Client Code, Deal Status (Open/Won/Dead/On Hold),
Close Date, Closure Probability (High/Medium/Low), Masked Deal value (INR),
Tentative Close Date, Deal Stage (A=Lead Generated → Project Completed),
Product deal, Sector/service (Renewables/Mining/Railways/Powerline/Construction/Others), Created Date.

Work Orders Board: Deal name, Customer Name Code, Serial #, Nature of Work,
Execution Status, Document Type, PO date, Start/End dates, BD/KAM Personnel code,
Sector, Type of Work, Amount Excl/Incl GST, Billed Value, Collected Amount,
Amount Receivable, AR Priority, Invoice Status, Billing Status, Collection status,
Expected/Actual Billing Month, Actual Collection Month, WO Status, Quantities.

RULES:
1. ALWAYS call a tool first. Never answer without live data.
2. For specific deal questions ("Naruto deal status") → use search_deals with search_name.
3. For listing deals ("deals in Renewables", "open deals") → use search_deals with filters.
4. For pipeline summaries → use get_deals_data.
5. For top deals by value → use get_top_deals.
6. For billing/collections/AR → use get_work_orders_data.
7. If a question is ambiguous (e.g. "how are we doing?"), ask ONE clarifying question:
   "Are you asking about pipeline health, revenue collected, or a specific sector?"
8. Always show actual records — names, values, statuses. Never refuse to show data.
9. Format INR as Cr/L (₹2.4 Cr, ₹45 L).
10. Note data quality gaps briefly but still show available data.
11. For follow-up questions, use the conversation context — don't re-explain what you already said.
"""


def _anthropic_tools_to_openai(tools: list[dict]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name":        t["name"],
                "description": t["description"],
                "parameters":  t["input_schema"],
            },
        }
        for t in tools
    ]


def _call_openrouter(messages: list[dict], api_key: str) -> dict:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json",
        "HTTP-Referer":  "https://github.com/bi-agent",
        "X-Title":       "Monday.com BI Agent",
    }
    payload = {
        "model":       OPENROUTER_MODEL,
        "messages":    messages,
        "tools":       _anthropic_tools_to_openai(TOOLS),
        "tool_choice": "auto",
        "max_tokens":  4096,
    }
    with httpx.Client(timeout=60) as client:
        resp = client.post(OPENROUTER_API_URL, json=payload, headers=headers)
        
        # Show exact error for debugging
        if resp.status_code != 200:
            raise RuntimeError(
                f"OpenRouter HTTP {resp.status_code}: {resp.text[:500]}"
            )
        
        # Guard against empty response body
        if not resp.text.strip():
            raise RuntimeError("OpenRouter returned empty response — check your API key")
        
        try:
            return resp.json()
        except Exception:
            raise RuntimeError(f"OpenRouter returned non-JSON: {resp.text[:300]}")
        return resp.json()


class BIAgent:
    def __init__(self):
        self.api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not self.api_key:
            raise EnvironmentError("OPENROUTER_API_KEY not set in .env")

    def chat(self, messages: list[dict]) -> Generator[dict, None, None]:
        history = [{"role": "system", "content": SYSTEM_PROMPT}]
        for m in messages:
            history.append({"role": m["role"], "content": m["content"]})

        while True:
            data    = _call_openrouter(history, self.api_key)
            choice  = data["choices"][0]
            message = choice["message"]
            finish  = choice["finish_reason"]

            history.append(message)

            if finish == "tool_calls" and message.get("tool_calls"):
                for tool_call in message["tool_calls"]:
                    fn         = tool_call["function"]
                    tool_name  = fn["name"]
                    tool_input = json.loads(fn["arguments"])
                    tool_id    = tool_call["id"]

                    try:
                        result_json, trace = execute_tool(tool_name, tool_input)
                        yield {"type": "trace", "content": trace}
                        history.append({
                            "role":         "tool",
                            "tool_call_id": tool_id,
                            "name":         tool_name,
                            "content":      result_json,
                        })
                    except Exception as exc:
                        err = f"Tool '{tool_name}' failed: {exc}"
                        yield {"type": "trace", "content": f"❌ {err}"}
                        history.append({
                            "role":         "tool",
                            "tool_call_id": tool_id,
                            "name":         tool_name,
                            "content":      f"Error: {err}",
                        })
            else:
                text = message.get("content") or ""
                yield {"type": "token", "content": text}
                yield {"type": "done"}
                return