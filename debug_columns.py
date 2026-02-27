import httpx
import os
from dotenv import load_dotenv

load_dotenv()

key      = os.environ["MONDAY_API_KEY"]
deals_id = os.environ["MONDAY_DEALS_BOARD_ID"]
wo_id    = os.environ["MONDAY_WO_BOARD_ID"]

for board_id, label in [(deals_id, "DEALS"), (wo_id, "WORK ORDERS")]:
    gql = "{boards(ids:[" + board_id + "]){columns{id title}items_page(limit:1){items{name column_values{id text}}}}}"
    
    r = httpx.post(
        "https://api.monday.com/v2",
        json={"query": gql},
        headers={
            "Authorization": key,
            "Content-Type": "application/json",
            "API-Version": "2023-10"
        },
        timeout=30
    )
    
    data = r.json()["data"]["boards"][0]
    col_map = {c["id"]: c["title"] for c in data["columns"]}
    
    print(f"\n=== {label} BOARD ===")
    print("Columns:")
    for cid, ctitle in col_map.items():
        print(f"  {cid:30s} -> {ctitle}")
    
    items = data["items_page"]["items"]
    if items:
        item = items[0]
        print(f"\nSample item: {item['name']}")
        for cv in item["column_values"]:
            title = col_map.get(cv["id"], cv["id"])
            print(f"  [{title:30s}] = {repr(cv['text'])}")