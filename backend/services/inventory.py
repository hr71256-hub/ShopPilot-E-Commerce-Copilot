"""
ShopPilot Inventory Service
Manages product catalog, atomic CSV persistence, thread-safe mutations,
and product lookup operations shared by both Manual and AI modes.
"""

import os
import threading
from datetime import datetime
from typing import List, Optional, Dict, Any
import pandas as pd
import numpy as np

PRODUCTS_CSV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "products.csv")

class InventoryService:
    def __init__(self, csv_path: str = PRODUCTS_CSV_PATH):
        self.csv_path = csv_path
        self._lock = threading.Lock()
        self._load_data()

    def _load_data(self):
        with self._lock:
            if os.path.exists(self.csv_path):
                self.df = pd.read_csv(self.csv_path, dtype={"product_id": str})
                self.df["price"] = pd.to_numeric(self.df["price"], errors="coerce").fillna(0.0)
                self.df["cost"] = pd.to_numeric(self.df["cost"], errors="coerce").fillna(0.0)
                self.df["stock"] = pd.to_numeric(self.df["stock"], errors="coerce").fillna(0).astype(int)
                self.df["reorder_level"] = pd.to_numeric(self.df["reorder_level"], errors="coerce").fillna(10).astype(int)
                self.df["description"] = self.df.get("description", "")
                self.df["description"] = self.df["description"].fillna("")
            else:
                self.df = pd.DataFrame(columns=[
                    "product_id", "name", "category", "price", "cost", 
                    "stock", "supplier", "reorder_level", "date_added", "description"
                ])

    def _save_data(self):
        # Atomic write back to CSV
        temp_path = f"{self.csv_path}.tmp"
        self.df.to_csv(temp_path, index=False, encoding="utf-8")
        if os.path.exists(self.csv_path):
            os.replace(temp_path, self.csv_path)
        else:
            os.rename(temp_path, self.csv_path)

    def get_all_dataframe(self) -> pd.DataFrame:
        with self._lock:
            return self.df.copy()

    def get_by_id(self, product_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            match = self.df[self.df["product_id"].str.upper() == product_id.upper()]
            if not match.empty:
                return match.iloc[0].to_dict()
            return None

    def find_by_name(self, name_query: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            query_clean = name_query.strip().lower()
            # Exact match
            exact = self.df[self.df["name"].str.lower() == query_clean]
            if not exact.empty:
                return exact.iloc[0].to_dict()
            # Starts with or contains
            contains = self.df[self.df["name"].str.lower().str.contains(query_clean, regex=False)]
            if not contains.empty:
                return contains.iloc[0].to_dict()
            return None

    def get_categories(self) -> List[str]:
        with self._lock:
            return sorted(self.df["category"].dropna().unique().tolist())

    def add_product(self, product_data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            # Generate ID if missing
            if not product_data.get("product_id"):
                existing_ids = self.df["product_id"].tolist()
                max_num = 0
                for pid in existing_ids:
                    if pid.startswith("PROD-"):
                        try:
                            num = int(pid.split("-")[1])
                            if num > max_num:
                                max_num = num
                        except ValueError:
                            pass
                product_data["product_id"] = f"PROD-{max_num + 1:03d}"

            product_id = str(product_data["product_id"]).strip()
            if not product_id or self.df["product_id"].str.casefold().eq(product_id.casefold()).any():
                raise ValueError("Product ID already exists or is blank.")
            product_data["product_id"] = product_id
            if not product_data.get("date_added"):
                product_data["date_added"] = datetime.now().strftime("%Y-%m-%d")

            new_row = pd.DataFrame([{
                "product_id": str(product_data["product_id"]),
                "name": str(product_data["name"]),
                "category": str(product_data["category"]),
                "price": float(product_data["price"]),
                "cost": float(product_data["cost"]),
                "stock": int(product_data["stock"]),
                "supplier": str(product_data.get("supplier", "Direct Supplier")),
                "reorder_level": int(product_data.get("reorder_level", 10)),
                "date_added": str(product_data["date_added"]),
                "description": product_data.get("description") or ""
            }])

            self.df = pd.concat([self.df, new_row], ignore_index=True)
            self._save_data()
            return product_data

    def update_product(self, product_id: str, update_fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            idx = self.df[self.df["product_id"].str.upper() == product_id.upper()].index
            if idx.empty:
                return None
            
            i = idx[0]
            for field, val in update_fields.items():
                if val is not None and field in self.df.columns:
                    if field in ["price", "cost"]:
                        self.df.at[i, field] = float(val)
                    elif field in ["stock", "reorder_level"]:
                        self.df.at[i, field] = max(0, int(val))
                    else:
                        self.df.at[i, field] = str(val)

            self._save_data()
            return self.df.iloc[i].to_dict()

    def adjust_stock(self, product_id: str, delta: Optional[int] = None, set_to: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self._lock:
            idx = self.df[self.df["product_id"].str.upper() == product_id.upper()].index
            if idx.empty:
                return None
            
            i = idx[0]
            current_stock = int(self.df.at[i, "stock"])
            if set_to is not None:
                new_stock = max(0, int(set_to))
            elif delta is not None:
                new_stock = max(0, current_stock + int(delta))
            else:
                return self.df.iloc[i].to_dict()

            self.df.at[i, "stock"] = new_stock
            self._save_data()
            return self.df.iloc[i].to_dict()

    def adjust_price(self, product_id: str, new_price: float) -> Optional[Dict[str, Any]]:
        with self._lock:
            idx = self.df[self.df["product_id"].str.upper() == product_id.upper()].index
            if idx.empty:
                return None
            
            i = idx[0]
            self.df.at[i, "price"] = round(float(new_price), 2)
            self._save_data()
            return self.df.iloc[i].to_dict()

    def update_category(self, product_id: str, new_category: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            idx = self.df[self.df["product_id"].str.upper() == product_id.upper()].index
            if idx.empty:
                return None
            
            i = idx[0]
            self.df.at[i, "category"] = new_category.strip()
            self._save_data()
            return self.df.iloc[i].to_dict()

    def delete_product(self, product_id: str) -> bool:
        with self._lock:
            initial_len = len(self.df)
            self.df = self.df[self.df["product_id"].str.upper() != product_id.upper()].reset_index(drop=True)
            if len(self.df) < initial_len:
                self._save_data()
                return True
            return False

    def batch_delete(self, category: Optional[str] = None) -> int:
        with self._lock:
            initial_len = len(self.df)
            if category:
                self.df = self.df[self.df["category"].str.lower() != category.strip().lower()].reset_index(drop=True)
            else:
                self.df = pd.DataFrame(columns=self.df.columns)
            deleted_count = initial_len - len(self.df)
            if deleted_count > 0:
                self._save_data()
            return deleted_count

    def ingest_csv(self, uploaded_df: pd.DataFrame, append: bool = False) -> int:
        with self._lock:
            required_cols = {"product_id", "name", "category", "price", "cost", "stock", "reorder_level"}
            missing = required_cols - set(uploaded_df.columns)
            if missing:
                raise ValueError(f"Uploaded CSV missing required columns: {missing}")

            cleaned_df = uploaded_df.copy()
            for field in ("product_id", "name", "category"):
                cleaned_df[field] = cleaned_df[field].fillna("").astype(str).str.strip()
                if cleaned_df[field].eq("").any():
                    raise ValueError(f"Every product row must have a {field}.")
            if cleaned_df["product_id"].str.casefold().duplicated().any():
                raise ValueError("Product IDs in the CSV must be unique.")
            if "description" not in cleaned_df.columns:
                descriptions = self.df.set_index(self.df["product_id"].str.casefold())["description"]
                cleaned_df["description"] = cleaned_df["product_id"].str.casefold().map(descriptions)
            cleaned_df["description"] = cleaned_df["description"].fillna("").astype(str)
            if cleaned_df["description"].str.len().gt(1000).any():
                raise ValueError("Product descriptions must be 1,000 characters or fewer.")
            for field in ("price", "cost", "stock", "reorder_level"):
                cleaned_df[field] = pd.to_numeric(cleaned_df[field], errors="coerce")
                values = cleaned_df[field]
                if not np.isfinite(values).all():
                    raise ValueError(f"Every product row must have a valid {field}.")
                if field in ("stock", "reorder_level") and (values.ge(0) & values.mod(1).eq(0)).all():
                    cleaned_df[field] = values.astype(int)
                elif field in ("stock", "reorder_level") or values.le(0).any():
                    raise ValueError(f"Invalid {field}. Prices and costs must be positive; stock and reorder levels must be whole and non-negative.")
            if "supplier" not in cleaned_df.columns:
                cleaned_df["supplier"] = "Imported Supplier"
            cleaned_df["supplier"] = cleaned_df["supplier"].fillna("Imported Supplier").astype(str)
            if "date_added" not in cleaned_df.columns:
                cleaned_df["date_added"] = datetime.now().strftime("%Y-%m-%d")
            cleaned_df["date_added"] = cleaned_df["date_added"].fillna(datetime.now().strftime("%Y-%m-%d")).astype(str)

            if append:
                incoming_ids = cleaned_df["product_id"].str.casefold()
                kept = self.df[~self.df["product_id"].str.casefold().isin(incoming_ids)]
                self.df = pd.concat([kept, cleaned_df], ignore_index=True)
            else:
                self.df = cleaned_df

            self._save_data()
            return len(cleaned_df)

# Global singleton instance
inventory_service = InventoryService()
