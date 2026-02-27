"""
scripts/setup_monday.py
One-time script: creates Monday.com boards and imports Deal + Work Order data.

Usage:
    MONDAY_API_KEY=<key> python scripts/setup_monday.py

Outputs the MONDAY_DEALS_BOARD_ID and MONDAY_WO_BOARD_ID to copy into .env
"""

import os
import sys
import json
import time

import pandas as pd
import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent.monday_client import MondayClient
from agent.normalizer import normalize_number

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DEALS_FILE = os.path.join(DATA_DIR, "Deal_funnel_Data.xlsx")
WO_FILE    = os.path.join(DATA_DIR, "Work_Order_Tracker_Data.xlsx")


def load_deals() -> pd.DataFrame:
    df = pd.read_excel(DEALS_FILE)
    # Drop spurious header rows
    df = df[~df["Deal Name"].isin(["Deal Name", "Deal name masked"])]
    return df.reset_index(drop=True)


def load_work_orders() -> pd.DataFrame:
    """Work Orders xlsx has real column headers in row 0."""
    raw = pd.read_excel(WO_FILE, header=0)
    # Row 0 contains the actual column headers
    real_cols = {old: str(new) for old, new in zip(raw.columns, raw.iloc[0].values)}
    df = raw.rename(columns=real_cols).iloc[1:].reset_index(drop=True)
    return df


def import_deals(client: MondayClient) -> str:
    print("▶ Creating Deal Funnel board...")
    board_id = client.create_board("Deal Funnel — BI Agent")
    print(f"  Board ID: {board_id}")

    # Add columns
    cols: dict[str, str] = {}
    col_defs = [
        ("owner",    "Owner Code",            "text"),
        ("client",   "Client Code",           "text"),
        ("status",   "Deal Status",           "text"),
        ("stage",    "Deal Stage",            "text"),
        ("sector",   "Sector/service",        "text"),
        ("value",    "Masked Deal value",     "numbers"),
        ("prob",     "Closure Probability",   "text"),
        ("product",  "Product deal",          "text"),
        ("close_a",  "Close Date (A)",        "date"),
        ("tent",     "Tentative Close Date",  "date"),
        ("created",  "Created Date",          "date"),
    ]
    print("  Adding columns...")
    for key, title, ctype in col_defs:
        cols[key] = client.add_column(board_id, title, ctype)

    df = load_deals()
    print(f"  Importing {len(df)} deals...")
    ok, fail = 0, 0
    for _, row in df.iterrows():
        name = str(row.get("Deal Name", "")).strip()
        if not name or name == "nan":
            continue
        cv: dict = {}
        if pd.notna(row.get("Owner code")):
            cv[cols["owner"]]  = {"text": str(row["Owner code"])}
        if pd.notna(row.get("Client Code")):
            cv[cols["client"]] = {"text": str(row["Client Code"])}
        if pd.notna(row.get("Deal Status")):
            cv[cols["status"]] = {"text": str(row["Deal Status"])}
        if pd.notna(row.get("Deal Stage")):
            cv[cols["stage"]]  = {"text": str(row["Deal Stage"])}
        if pd.notna(row.get("Sector/service")):
            cv[cols["sector"]] = {"text": str(row["Sector/service"])}
        if pd.notna(row.get("Masked Deal value")):
            cv[cols["value"]]  = str(row["Masked Deal value"])
        if pd.notna(row.get("Closure Probability")):
            cv[cols["prob"]]   = {"text": str(row["Closure Probability"])}
        if pd.notna(row.get("Product deal")):
            cv[cols["product"]]= {"text": str(row["Product deal"])}
        try:
            client.create_item(board_id, name, cv)
            ok += 1
            time.sleep(0.05)  # gentle rate limiting
        except Exception as e:
            fail += 1
            if fail <= 5:
                print(f"    ⚠ '{name}': {e}")

    print(f"  ✓ {ok} imported, {fail} failed")
    return board_id


def import_work_orders(client: MondayClient) -> str:
    print("▶ Creating Work Orders board...")
    board_id = client.create_board("Work Orders — BI Agent")
    print(f"  Board ID: {board_id}")

    cols: dict[str, str] = {}
    col_defs = [
        ("serial",     "Serial #",                                      "text"),
        ("client",     "Customer Name Code",                            "text"),
        ("owner",      "BD/KAM Personnel code",                        "text"),
        ("sector",     "Sector",                                        "text"),
        ("nature",     "Nature of Work",                               "text"),
        ("type",       "Type of Work",                                  "text"),
        ("exec_st",    "Execution Status",                              "text"),
        ("wo_st",      "WO Status (billed)",                           "text"),
        ("bill_st",    "Billing Status",                               "text"),
        ("coll_st",    "Collection status",                            "text"),
        ("inv_st",     "Invoice Status",                               "text"),
        ("amt_excl",   "Amount in Rupees (Excl of GST) (Masked)",     "numbers"),
        ("amt_incl",   "Amount in Rupees (Incl of GST) (Masked)",     "numbers"),
        ("bil_excl",   "Billed Value in Rupees (Excl of GST.) (Masked)", "numbers"),
        ("bil_incl",   "Billed Value in Rupees (Incl of GST.) (Masked)", "numbers"),
        ("collected",  "Collected Amount in Rupees (Incl of GST.) (Masked)", "numbers"),
        ("receivable", "Amount Receivable (Masked)",                   "numbers"),
        ("exp_bill",   "Expected Billing Month",                       "text"),
        ("act_bill",   "Actual Billing Month",                         "text"),
        ("act_coll",   "Actual Collection Month",                      "text"),
    ]
    print("  Adding columns...")
    for key, title, ctype in col_defs:
        cols[key] = client.add_column(board_id, title, ctype)

    df = load_work_orders()
    print(f"  Importing {len(df)} work orders...")

    TEXT_MAP = {
        "serial":    "Serial #",
        "client":    "Customer Name Code",
        "owner":     "BD/KAM Personnel code",
        "sector":    "Sector",
        "nature":    "Nature of Work",
        "type":      "Type of Work",
        "exec_st":   "Execution Status",
        "wo_st":     "WO Status (billed)",
        "bill_st":   "Billing Status",
        "coll_st":   "Collection status",
        "inv_st":    "Invoice Status",
        "exp_bill":  "Expected Billing Month",
        "act_bill":  "Actual Billing Month",
        "act_coll":  "Actual Collection Month",
    }
    NUM_MAP = {
        "amt_excl":   "Amount in Rupees (Excl of GST) (Masked)",
        "amt_incl":   "Amount in Rupees (Incl of GST) (Masked)",
        "bil_excl":   "Billed Value in Rupees (Excl of GST.) (Masked)",
        "bil_incl":   "Billed Value in Rupees (Incl of GST.) (Masked)",
        "collected":  "Collected Amount in Rupees (Incl of GST.) (Masked)",
        "receivable": "Amount Receivable (Masked)",
    }

    ok, fail = 0, 0
    for _, row in df.iterrows():
        name = str(row.get("Deal name masked", "")).strip()
        if not name or name in ("nan", "Deal name masked"):
            continue
        cv: dict = {}
        for key, df_col in TEXT_MAP.items():
            val = row.get(df_col)
            if pd.notna(val) and str(val).strip():
                cv[cols[key]] = {"text": str(val)[:255]}
        for key, df_col in NUM_MAP.items():
            val = normalize_number(row.get(df_col))
            if val is not None:
                cv[cols[key]] = str(val)
        try:
            client.create_item(board_id, name, cv)
            ok += 1
            time.sleep(0.05)
        except Exception as e:
            fail += 1
            if fail <= 5:
                print(f"    ⚠ '{name}': {e}")

    print(f"  ✓ {ok} imported, {fail} failed")
    return board_id


def main():
    api_key = os.environ.get("MONDAY_API_KEY", "")
    if not api_key:
        print("ERROR: set MONDAY_API_KEY environment variable")
        sys.exit(1)

    client = MondayClient(api_key)

    print("=" * 55)
    print("Monday.com BI Agent — Board Setup")
    print("=" * 55)

    deals_board_id = import_deals(client)
    wo_board_id    = import_work_orders(client)

    print()
    print("=" * 55)
    print("✅  Setup complete! Add these to your .env:")
    print("=" * 55)
    print(f"MONDAY_DEALS_BOARD_ID={deals_board_id}")
    print(f"MONDAY_WO_BOARD_ID={wo_board_id}")
    print()
    print("Board URLs:")
    print(f"  https://your-org.monday.com/boards/{deals_board_id}")
    print(f"  https://your-org.monday.com/boards/{wo_board_id}")


if __name__ == "__main__":
    main()
