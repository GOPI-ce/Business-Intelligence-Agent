import json
import httpx
from typing import Any

MONDAY_API_URL = "https://api.monday.com/v2"


class MondayClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.headers = {
            "Authorization": api_key,
            "Content-Type":  "application/json",
            "API-Version":   "2023-10",
        }

    def query(self, gql: str) -> dict[str, Any]:
        with httpx.Client(timeout=30) as client:
            resp = client.post(MONDAY_API_URL, json={"query": gql}, headers=self.headers)
            resp.raise_for_status()
            data = resp.json()
            if "errors" in data:
                raise RuntimeError(f"Monday.com API error: {data['errors']}")
            return data.get("data", {})

    def get_board_info(self, board_id: str) -> dict:
        gql = f"""
        {{
          boards(ids: [{board_id}]) {{
            id name items_count
            columns {{ id title type }}
          }}
        }}
        """
        data = self.query(gql)
        boards = data.get("boards", [])
        return boards[0] if boards else {}

    def get_board_items(self, board_id: str, limit: int = 500) -> list[dict]:
        """
        Fetch columns + items in ONE query.
        Keys each item by column TITLE so normalizer works correctly.
        """
        gql = f"""
        {{
          boards(ids: [{board_id}]) {{
            columns {{ id title }}
            items_page(limit: {limit}) {{
              items {{
                id
                name
                column_values {{
                  id
                  text
                }}
              }}
            }}
          }}
        }}
        """
        data = self.query(gql)
        boards = data.get("boards", [])
        if not boards:
            return []

        board      = boards[0]
        # Build id -> title map from this same response
        col_map    = {col["id"]: col["title"] for col in board.get("columns", [])}
        raw_items  = board.get("items_page", {}).get("items", [])

        result = []
        for item in raw_items:
            row = {"_id": item["id"], "_name": item["name"]}
            for cv in item.get("column_values", []):
                # Use human-readable title as key
                title      = col_map.get(cv["id"], cv["id"])
                row[title] = cv.get("text") or ""
            result.append(row)

        # Debug: print first item keys to confirm mapping works
        if result:
            print(f"[DEBUG] Board {board_id} — columns mapped: {list(result[0].keys())}")

        return result

    def create_board(self, name: str, kind: str = "public") -> str:
        gql = f"""
        mutation {{
          create_board(board_name: {json.dumps(name)}, board_kind: {kind}) {{
            id
          }}
        }}
        """
        data = self.query(gql)
        return data["create_board"]["id"]

    def add_column(self, board_id: str, title: str, col_type: str) -> str:
        gql = f"""
        mutation {{
          create_column(
            board_id: {board_id},
            title: {json.dumps(title)},
            column_type: {col_type}
          ) {{ id }}
        }}
        """
        data = self.query(gql)
        return data["create_column"]["id"]

    def create_item(self, board_id: str, name: str, column_values: dict) -> str:
        cv_json = json.dumps(json.dumps(column_values))
        gql = f"""
        mutation {{
          create_item(
            board_id: {board_id},
            item_name: {json.dumps(name)},
            column_values: {cv_json}
          ) {{ id }}
        }}
        """
        data = self.query(gql)
        return data["create_item"]["id"]