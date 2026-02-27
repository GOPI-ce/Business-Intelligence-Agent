"""
normalizer.py — handles ALL columns from both CSV files
"""

from typing import Optional
import re

SECTOR_MAP = {
    "renewable": "Renewables", "renewables": "Renewables",
    "solar": "Renewables", "wind": "Renewables", "energy": "Renewables",
    "mining": "Mining", "mine": "Mining",
    "railways": "Railways", "railway": "Railways", "rail": "Railways",
    "powerline": "Powerline", "power line": "Powerline",
    "construction": "Construction", "manufacturing": "Manufacturing",
    "dsp": "DSP", "tender": "Tender", "aviation": "Aviation",
    "security": "Security and Surveillance",
    "others": "Others", "other": "Others",
}

HEADER_SENTINEL_NAMES = {
    "deal name", "deal name masked", "deal stage", "deal status",
    "sector/service", "bd/kam personnel code", "owner code", "client code",
}


def normalize_sector(raw: str) -> str:
    if not raw or not raw.strip():
        return "Unknown"
    lowered = raw.strip().lower()
    for key, canonical in SECTOR_MAP.items():
        if key in lowered:
            return canonical
    return raw.strip().title()


def normalize_number(val) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[₹$,\s]", "", str(val)).strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def is_header_row(name: str) -> bool:
    return name.strip().lower() in HEADER_SENTINEL_NAMES


def fmt_inr(amount) -> str:
    if amount is None:
        return "N/A"
    amount = float(amount)
    if amount >= 1e7:
        return f"₹{amount/1e7:.2f} Cr"
    if amount >= 1e5:
        return f"₹{amount/1e5:.1f} L"
    return f"₹{amount:,.0f}"


def group_by(records: list[dict], key: str, value_field: str = "value") -> dict:
    out = {}
    for r in records:
        k = r.get(key) or "Unknown"
        if k not in out:
            out[k] = {"count": 0, "value": 0.0}
        out[k]["count"] += 1
        v = r.get(value_field)
        if v is not None:
            out[k]["value"] += v
    return dict(sorted(out.items(), key=lambda x: -x[1]["value"]))


def _get(item: dict, *keys) -> str:
    """Try multiple key names, return first non-empty value."""
    for k in keys:
        v = item.get(k)
        if v is not None and str(v).strip() and str(v).strip() != "nan":
            return str(v).strip()
    return ""


def parse_deals(items: list[dict]) -> tuple[list[dict], dict]:
    """
    Parse deal items. Covers ALL columns from Deal_funnel_Data.xlsx:
    Deal Name, Owner code, Client Code, Deal Status, Close Date (A),
    Closure Probability, Masked Deal value, Tentative Close Date,
    Deal Stage, Product deal, Sector/service, Created Date
    """
    deals = []
    quality = {
        "total_raw": len(items),
        "skipped_headers": 0,
        "missing_value": 0,
        "missing_sector": 0,
        "missing_status": 0,
    }

    if items:
        sample_keys = [k for k in items[0].keys() if not k.startswith("_")]
        print(f"[DEBUG] Deal columns from Monday.com: {sample_keys}")

    for item in items:
        name = item.get("_name", "").strip()
        if is_header_row(name) or not name:
            quality["skipped_headers"] += 1
            continue

        sector_raw  = _get(item, "Sector/service", "Sector / service", "Sector", "sector")
        value_raw   = _get(item, "Masked Deal value", "Deal value", "Value", "value")
        status_raw  = _get(item, "Deal Status", "Status", "status")
        stage_raw   = _get(item, "Deal Stage", "Stage", "stage")
        prob_raw    = _get(item, "Closure Probability", "Probability", "probability")
        owner_raw   = _get(item, "Owner code", "Owner", "owner")
        client_raw  = _get(item, "Client Code", "Client", "client")
        product_raw = _get(item, "Product deal", "Product", "product")
        close_date  = _get(item, "Close Date (A)", "Close Date", "close_date")
        tent_close  = _get(item, "Tentative Close Date", "Tentative Close")
        created     = _get(item, "Created Date", "Created")

        sector = normalize_sector(sector_raw)
        value  = normalize_number(value_raw)
        status = status_raw
        stage  = stage_raw

        if value is None:       quality["missing_value"] += 1
        if sector == "Unknown": quality["missing_sector"] += 1
        if not status:          quality["missing_status"] += 1

        deals.append({
            "name":            name,
            "owner":           owner_raw,
            "client":          client_raw,
            "status":          status,
            "stage":           stage,
            "sector":          sector,
            "value":           value,
            "value_fmt":       fmt_inr(value),
            "probability":     prob_raw,
            "product":         product_raw,
            "close_date":      close_date,
            "tentative_close": tent_close,
            "created":         created,
        })

    quality["parsed"] = len(deals)
    return deals, quality


def parse_work_orders(items: list[dict]) -> tuple[list[dict], dict]:
    """
    Parse WO items. Covers ALL columns from Work_Order_Tracker_Data.xlsx:
    Deal name masked, Customer Name Code, Serial #, Nature of Work,
    Last executed month, Execution Status, Data Delivery Date, Date of PO/LOI,
    Document Type, Probable Start Date, Probable End Date, BD/KAM Personnel code,
    Sector, Type of Work, Skylark software platform, Last invoice date,
    latest invoice no., Amount (Excl GST), Amount (Incl GST),
    Billed Value (Excl GST), Billed Value (Incl GST),
    Collected Amount (Incl GST), Amount to be billed (Excl GST),
    Amount to be billed (Incl GST), Amount Receivable,
    AR Priority account, Quantity by Ops, Quantities as per PO,
    Quantity billed, Balance in quantity, Invoice Status,
    Expected Billing Month, Actual Billing Month, Actual Collection Month,
    WO Status (billed), Collection status, Collection Date, Billing Status
    """
    wos = []
    quality = {
        "total_raw": len(items),
        "skipped_headers": 0,
        "missing_amount": 0,
        "missing_sector": 0,
    }

    if items:
        sample_keys = [k for k in items[0].keys() if not k.startswith("_")]
        print(f"[DEBUG] WO columns from Monday.com: {sample_keys}")

    for item in items:
        name = item.get("_name", "").strip()
        if is_header_row(name) or not name:
            quality["skipped_headers"] += 1
            continue

        sector      = normalize_sector(_get(item, "Sector", "sector"))
        amount_excl = normalize_number(_get(item, "Amount in Rupees (Excl of GST) (Masked)", "Amount (Excl GST)", "Contract Value"))
        amount_incl = normalize_number(_get(item, "Amount in Rupees (Incl of GST) (Masked)", "Amount (Incl GST)"))
        billed_excl = normalize_number(_get(item, "Billed Value in Rupees (Excl of GST.) (Masked)", "Billed Value (Excl of GST.) (Masked)", "Billed (Excl GST)"))
        billed_incl = normalize_number(_get(item, "Billed Value in Rupees (Incl of GST.) (Masked)", "Billed (Incl GST)"))
        collected   = normalize_number(_get(item, "Collected Amount in Rupees (Incl of GST.) (Masked)", "Collected Amount", "Collected"))
        to_bill_excl= normalize_number(_get(item, "Amount to be billed in Rs. (Exl. of GST) (Masked)", "Amount to be billed (Excl GST)"))
        to_bill_incl= normalize_number(_get(item, "Amount to be billed in Rs. (Incl. of GST) (Masked)", "Amount to be billed (Incl GST)"))
        receivable  = normalize_number(_get(item, "Amount Receivable (Masked)", "Amount Receivable", "Receivable"))

        if amount_excl is None: quality["missing_amount"] += 1
        if sector == "Unknown": quality["missing_sector"] += 1

        wos.append({
            "name":                 name,
            "serial":               _get(item, "Serial #", "Serial"),
            "client":               _get(item, "Customer Name Code", "Client"),
            "owner":                _get(item, "BD/KAM Personnel code", "Owner"),
            "sector":               sector,
            "nature":               _get(item, "Nature of Work"),
            "type_of_work":         _get(item, "Type of Work"),
            "exec_status":          _get(item, "Execution Status", "Status"),
            "document_type":        _get(item, "Document Type"),
            "last_exec_month":      _get(item, "Last executed month of recurring project"),
            "data_delivery_date":   _get(item, "Data Delivery Date"),
            "po_date":              _get(item, "Date of PO/LOI"),
            "start_date":           _get(item, "Probable Start Date"),
            "end_date":             _get(item, "Probable End Date"),
            "skylark_platform":     _get(item, "Is any Skylark software platform part of the client deliverables in this deal?"),
            "last_invoice_date":    _get(item, "Last invoice date"),
            "latest_invoice_no":    _get(item, "latest invoice no."),
            "wo_status":            _get(item, "WO Status (billed)", "WO Status"),
            "billing_status":       _get(item, "Billing Status"),
            "invoice_status":       _get(item, "Invoice Status"),
            "collection_status":    _get(item, "Collection status", "Collection Status"),
            "collection_date":      _get(item, "Collection Date"),
            "ar_priority":          _get(item, "AR Priority account"),
            "qty_by_ops":           _get(item, "Quantity by Ops"),
            "qty_as_per_po":        _get(item, "Quantities as per PO"),
            "qty_billed":           _get(item, "Quantity billed (till date)"),
            "qty_balance":          _get(item, "Balance in quantity"),
            "exp_billing_month":    _get(item, "Expected Billing Month"),
            "act_billing_month":    _get(item, "Actual Billing Month"),
            "act_collection_month": _get(item, "Actual Collection Month"),
            "amount_excl":          amount_excl,
            "amount_incl":          amount_incl,
            "amount_excl_fmt":      fmt_inr(amount_excl),
            "amount_incl_fmt":      fmt_inr(amount_incl),
            "billed_excl":          billed_excl,
            "billed_incl":          billed_incl,
            "billed_excl_fmt":      fmt_inr(billed_excl),
            "to_bill_excl":         to_bill_excl,
            "to_bill_incl":         to_bill_incl,
            "collected":            collected,
            "collected_fmt":        fmt_inr(collected),
            "receivable":           receivable,
            "receivable_fmt":       fmt_inr(receivable),
        })

    quality["parsed"] = len(wos)
    return wos, quality