"""
In-memory data store for Atlascare mock datasets.
Loads JSON datasets for orders, crm, kb and payments
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

def _default_data_dir() -> Path:
    #Default: root /data
    return Path(__file__).resolve().parent.parent / "data"

def _load(path: Path) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)

class DataStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.reload()

    def reload(self) -> None:
        """Reload data from disk into memory."""
        self.orders: list[dict] = _load(self.data_dir / "orders.json")["orders"]
        crm = _load(self.data_dir / "crm_cases.json")
        self.customers: list[dict] = crm["customers"]
        self.cases: list[dict] = crm["cases"]
        self.kb_articles: list[dict] = _load(self.data_dir / "kb_articles.json")["articles"]
        self.payment_config: dict = _load(self.data_dir / "payment_config.json")

    def find_order(self, order_id: str) -> Optional[dict]:
        return next((o for o in self.orders if o["order_id"] == order_id), None)

    def find_customer(self, customer_id: str) -> Optional[dict]:
        return next((c for c in self.customers if c["customer_id"] == customer_id), None)


@lru_cache
def get_store() -> DataStore:
    data_dir = Path(os.environ.get("DATA_DIR", str(_default_data_dir())))
    return DataStore(data_dir)