"""
ShopPilot Analytics Engine
Leverages Pandas and NumPy for high-performance statistical modeling,
KPI generation, trend computation, stock coverage, demand analysis,
and automated anomaly detection.
"""

import os
import threading
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import pandas as pd
import numpy as np

from backend.services.inventory import inventory_service
from backend.models import (
    DashboardKPIs,
    SalesTrendPoint,
    CategoryPerformance,
    BusinessAlert,
    ProductDetail,
    SystemStatus
)

ORDERS_CSV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "orders.csv")

class AnalyticsService:
    def __init__(self, orders_csv_path: str = ORDERS_CSV_PATH):
        self.orders_csv_path = orders_csv_path
        self._lock = threading.Lock()
        self._load_orders()

    def _load_orders(self):
        with self._lock:
            if os.path.exists(self.orders_csv_path):
                self.orders_df = pd.read_csv(self.orders_csv_path, dtype={"product_id": str, "order_id": str})
                self.orders_df["quantity"] = pd.to_numeric(self.orders_df["quantity"], errors="coerce").fillna(1).astype(int)
                self.orders_df["unit_price"] = pd.to_numeric(self.orders_df["unit_price"], errors="coerce").fillna(0.0)
                self.orders_df["order_date"] = pd.to_datetime(self.orders_df["order_date"], errors="coerce")
                self.orders_df["total_line_revenue"] = self.orders_df["quantity"] * self.orders_df["unit_price"]
            else:
                self.orders_df = pd.DataFrame(columns=[
                    "order_id", "product_id", "quantity", "unit_price", "order_date", "customer_region", "total_line_revenue"
                ])

    def reload_data(self):
        self._load_orders()

    def get_enriched_products(self) -> List[Dict[str, Any]]:
        """
        Enriches inventory with sales metrics, demand trends, coverage days,
        stock status, and performance classification via Pandas.
        """
        prod_df = inventory_service.get_all_dataframe()
        if prod_df.empty:
            return []

        orders = self.orders_df.copy()
        
        # Determine analysis timeline
        max_date = orders["order_date"].max() if not orders.empty and orders["order_date"].notna().any() else pd.to_datetime(datetime.now())
        recent_7d_start = max_date - pd.Timedelta(days=7)
        prev_7d_start = max_date - pd.Timedelta(days=14)

        # Historical totals and rolling sales velocity serve different metrics.
        if not orders.empty:
            sales_summary = orders.groupby("product_id").agg(
                units_sold=("quantity", "sum"),
                total_revenue=("total_line_revenue", "sum")
            ).reset_index()

            # Recent 7 days sales
            recent_orders = orders[orders["order_date"] > recent_7d_start]
            recent_summary = recent_orders.groupby("product_id")["quantity"].sum().reset_index().rename(
                columns={"quantity": "sales_recent_7d"}
            )

            # Previous 7 days sales (days 8 to 14)
            prev_orders = orders[(orders["order_date"] > prev_7d_start) & (orders["order_date"] <= recent_7d_start)]
            prev_summary = prev_orders.groupby("product_id")["quantity"].sum().reset_index().rename(
                columns={"quantity": "sales_prev_7d"}
            )

            # Merge with products
            enriched = prod_df.merge(sales_summary, on="product_id", how="left")
            enriched = enriched.merge(recent_summary, on="product_id", how="left")
            enriched = enriched.merge(prev_summary, on="product_id", how="left")
        else:
            enriched = prod_df.copy()
            enriched["units_sold"] = 0
            enriched["total_revenue"] = 0.0
            enriched["sales_recent_7d"] = 0
            enriched["sales_prev_7d"] = 0

        # Fill NaNs
        enriched["units_sold"] = enriched["units_sold"].fillna(0).astype(int)
        enriched["total_revenue"] = enriched["total_revenue"].fillna(0.0)
        enriched["sales_recent_7d"] = enriched["sales_recent_7d"].fillna(0).astype(int)
        enriched["sales_prev_7d"] = enriched["sales_prev_7d"].fillna(0).astype(int)

        # Financial metrics
        enriched["total_cost"] = enriched["units_sold"] * enriched["cost"]
        enriched["profit"] = enriched["total_revenue"] - enriched["total_cost"]
        enriched["profit_margin"] = np.where(
            enriched["total_revenue"] > 0,
            (enriched["profit"] / enriched["total_revenue"]) * 100.0,
            0.0
        )

        recent_30d = orders[orders["order_date"] > max_date - pd.Timedelta(days=30)]
        recent_units = recent_30d.groupby("product_id")["quantity"].sum()
        enriched["units_sold_30d"] = enriched["product_id"].map(recent_units).fillna(0).astype(int)
        enriched["avg_daily_sales"] = (enriched["units_sold_30d"] / 30.0).round(2)

        # Stock coverage in days: stock / avg_daily_sales
        enriched["stock_coverage_days"] = np.where(
            enriched["avg_daily_sales"] > 0,
            (enriched["stock"] / enriched["avg_daily_sales"]).round(1),
            np.where(enriched["stock"] > 0, 999.0, 0.0)
        )

        # Demand Trend Classification
        # Compare recent 7 days vs previous 7 days
        def classify_demand(row):
            rec = row["sales_recent_7d"]
            prv = row["sales_prev_7d"]
            if prv == 0:
                return "Increasing" if rec > 2 else "Stable"
            pct_change = ((rec - prv) / prv) * 100.0
            if pct_change >= 15.0:
                return "Increasing"
            elif pct_change <= -15.0:
                return "Declining"
            return "Stable"

        enriched["demand_trend"] = enriched.apply(classify_demand, axis=1)

        # Stock Status Classification
        def classify_stock(row):
            stk = row["stock"]
            reorder = row["reorder_level"]
            coverage = row["stock_coverage_days"]
            if stk == 0:
                return "Out of Stock"
            if stk <= 3:
                return "Critical"
            if stk <= reorder:
                return "Low Stock"
            if coverage > 90 and stk >= 50:
                return "Overstock"
            return "Healthy"

        enriched["stock_status"] = enriched.apply(classify_stock, axis=1)

        # Performance Classification
        if not enriched.empty:
            units_80pct = enriched["units_sold_30d"].quantile(0.75)
            units_20pct = enriched["units_sold_30d"].quantile(0.25)
            
            def classify_perf(row):
                u = row["units_sold_30d"]
                s = row["stock"]
                if u >= units_80pct and u > 10:
                    return "Best Seller"
                if s > 40 and u <= 3:
                    return "Slow Moving"
                if u <= units_20pct:
                    return "Underperforming"
                return "Average"

            enriched["performance"] = enriched.apply(classify_perf, axis=1)
        else:
            enriched["performance"] = "Average"

        # AI Insight snippet generation
        def make_insight(row):
            rec = row["sales_recent_7d"]
            prv = row["sales_prev_7d"]
            cov = row["stock_coverage_days"]
            stk = row["stock"]
            name = row["name"]
            
            if prv > 0:
                pct = ((rec - prv) / prv) * 100.0
                direction = "increased" if pct >= 0 else "decreased"
                trend_msg = f"Demand {direction} {abs(pct):.1f}% over the previous 7-day period"
            else:
                trend_msg = f"Recorded {rec} unit sales over the recent 7-day period"

            if stk == 0:
                cov_msg = "Product is currently out of stock. Immediate replenishment required."
            elif cov >= 999:
                cov_msg = "Stock velocity is currently stagnant. Consider promotional pricing."
            else:
                cov_msg = f"Current stock covers approximately {cov:.1f} days of average sales."

            return f"{trend_msg}. {cov_msg}"

        enriched["ai_insight"] = enriched.apply(make_insight, axis=1)

        # Convert to records
        records = []
        for _, row in enriched.iterrows():
            item = row.to_dict()
            item["price"] = round(float(item["price"]), 2)
            item["cost"] = round(float(item["cost"]), 2)
            item["revenue"] = round(float(item["total_revenue"]), 2)
            item["profit"] = round(float(item["profit"]), 2)
            item["profit_margin"] = round(float(item["profit_margin"]), 1)
            item["avg_daily_sales"] = float(item["avg_daily_sales"])
            item["stock_coverage_days"] = float(item["stock_coverage_days"])
            item["stock"] = int(item["stock"])
            item["reorder_level"] = int(item["reorder_level"])
            item["units_sold"] = int(item["units_sold"])
            records.append(item)

        return records

    def get_dashboard_kpis(self) -> DashboardKPIs:
        enriched = self.get_enriched_products()
        orders = self.orders_df.copy()

        total_rev = sum(p["revenue"] for p in enriched)
        total_profit = sum(p["profit"] for p in enriched)
        total_orders = orders["order_id"].nunique() if not orders.empty else 0
        total_products = len(enriched)
        aov = round(total_rev / total_orders, 2) if total_orders > 0 else 0.0
        inv_value = sum(p["stock"] * p["cost"] for p in enriched)
        low_stock = sum(1 for p in enriched if p["stock_status"] in ["Low Stock", "Critical"])
        out_of_stock = sum(1 for p in enriched if p["stock_status"] == "Out of Stock")

        # Calculate period growth (last 14 days vs prior 14 days)
        rev_growth = 0.0
        order_growth = 0.0
        profit_growth = 0.0

        if not orders.empty and orders["order_date"].notna().any():
            max_date = orders["order_date"].max()
            split_date = max_date - pd.Timedelta(days=14)
            prior_split = max_date - pd.Timedelta(days=28)

            recent_orders = orders[orders["order_date"] > split_date]
            prior_orders = orders[(orders["order_date"] > prior_split) & (orders["order_date"] <= split_date)]

            rec_rev = recent_orders["total_line_revenue"].sum()
            prv_rev = prior_orders["total_line_revenue"].sum()
            if prv_rev > 0:
                rev_growth = round(((rec_rev - prv_rev) / prv_rev) * 100.0, 1)

            rec_ords = recent_orders["order_id"].nunique()
            prv_ords = prior_orders["order_id"].nunique()
            if prv_ords > 0:
                order_growth = round(((rec_ords - prv_ords) / prv_ords) * 100.0, 1)

            # Profit growth estimation
            cost_map = dict(zip(inventory_service.get_all_dataframe()["product_id"], inventory_service.get_all_dataframe()["cost"]))
            recent_orders = recent_orders.copy()
            recent_orders["cost"] = recent_orders["product_id"].map(cost_map).fillna(0.0)
            rec_profit = (recent_orders["total_line_revenue"] - (recent_orders["quantity"] * recent_orders["cost"])).sum()

            prior_orders = prior_orders.copy()
            prior_orders["cost"] = prior_orders["product_id"].map(cost_map).fillna(0.0)
            prv_profit = (prior_orders["total_line_revenue"] - (prior_orders["quantity"] * prior_orders["cost"])).sum()

            if prv_profit > 0:
                profit_growth = round(((rec_profit - prv_profit) / prv_profit) * 100.0, 1)

        return DashboardKPIs(
            total_revenue=round(total_rev, 2),
            total_orders=total_orders,
            total_products=total_products,
            total_profit=round(total_profit, 2),
            average_order_value=aov,
            inventory_value=round(inv_value, 2),
            low_stock_count=low_stock,
            out_of_stock_count=out_of_stock,
            revenue_growth_pct=rev_growth,
            order_growth_pct=order_growth,
            profit_growth_pct=profit_growth
        )

    def get_sales_trend(self) -> List[SalesTrendPoint]:
        orders = self.orders_df.copy()
        if orders.empty or not orders["order_date"].notna().any():
            return []

        cost_map = dict(zip(inventory_service.get_all_dataframe()["product_id"], inventory_service.get_all_dataframe()["cost"]))
        orders["cost"] = orders["product_id"].map(cost_map).fillna(0.0)
        orders["line_profit"] = orders["total_line_revenue"] - (orders["quantity"] * orders["cost"])
        orders["date_str"] = orders["order_date"].dt.strftime("%Y-%m-%d")

        daily = orders.groupby("date_str").agg(
            revenue=("total_line_revenue", "sum"),
            orders=("order_id", "nunique"),
            profit=("line_profit", "sum")
        ).reset_index().sort_values("date_str")

        points = []
        for _, row in daily.iterrows():
            points.append(SalesTrendPoint(
                date=str(row["date_str"]),
                revenue=round(float(row["revenue"]), 2),
                orders=int(row["orders"]),
                profit=round(float(row["profit"]), 2)
            ))
        return points

    def get_period_sales(self, start, end, products, group_by="product_id"):
        """Aggregate order line items over an inclusive calendar window."""
        catalog = pd.DataFrame(products, columns=["product_id", "name", "category", "cost"])
        orders = self.orders_df
        period = orders[(orders["order_date"] >= pd.Timestamp(start)) &
                        (orders["order_date"] < pd.Timestamp(end) + pd.Timedelta(days=1))]
        period = period.merge(catalog, on="product_id", how="inner")
        period["profit"] = period["total_line_revenue"] - period["quantity"] * period["cost"]
        grouped = period.groupby(group_by).agg(
            units=("quantity", "sum"),
            revenue=("total_line_revenue", "sum"),
            profit=("profit", "sum"),
            orders=("order_id", "nunique"),
        )
        return {
            "by_group": grouped.to_dict(orient="index"),
            "units": int(period["quantity"].sum()),
            "revenue": float(period["total_line_revenue"].sum()),
            "profit": float(period["profit"].sum()),
            "orders": int(period["order_id"].nunique()),
        }

    def get_latest_day_sales(self) -> Dict[str, Any]:
        """
        Returns sales summary for the latest recorded day in the dataset.
        """
        orders = self.orders_df.copy()
        if orders.empty or not orders["order_date"].notna().any():
            return {"date": None, "total_units": 0, "total_orders": 0, "total_revenue": 0.0, "products_sold": []}

        max_date = orders["order_date"].max()
        date_str = max_date.strftime("%Y-%m-%d")

        day_orders = orders[orders["order_date"].dt.date == max_date.date()].copy()
        day_orders["revenue"] = day_orders["quantity"] * day_orders["unit_price"]

        total_units = int(day_orders["quantity"].sum())
        total_orders = int(day_orders["order_id"].nunique())
        total_rev = round(float(day_orders["revenue"].sum()), 2)

        prod_map = dict(zip(inventory_service.get_all_dataframe()["product_id"], inventory_service.get_all_dataframe()["name"]))

        by_prod = day_orders.groupby("product_id").agg(
            units=("quantity", "sum"),
            revenue=("revenue", "sum")
        ).reset_index().sort_values("units", ascending=False)

        products_sold = []
        for _, r in by_prod.iterrows():
            pid = r["product_id"]
            products_sold.append({
                "product_id": pid,
                "name": prod_map.get(pid, pid),
                "units": int(r["units"]),
                "revenue": round(float(r["revenue"]), 2)
            })

        return {
            "date": date_str,
            "total_units": total_units,
            "total_orders": total_orders,
            "total_revenue": total_rev,
            "products_sold": products_sold
        }

    def get_category_performance(self) -> List[CategoryPerformance]:
        enriched = self.get_enriched_products()
        if not enriched:
            return []

        df = pd.DataFrame(enriched)
        grouped = df.groupby("category").agg(
            revenue=("revenue", "sum"),
            profit=("profit", "sum"),
            units_sold=("units_sold", "sum"),
            product_count=("product_id", "count")
        ).reset_index()

        grouped["margin_pct"] = np.where(
            grouped["revenue"] > 0,
            (grouped["profit"] / grouped["revenue"]) * 100.0,
            0.0
        )

        results = []
        for _, row in grouped.sort_values("revenue", ascending=False).iterrows():
            results.append(CategoryPerformance(
                category=str(row["category"]),
                revenue=round(float(row["revenue"]), 2),
                profit=round(float(row["profit"]), 2),
                units_sold=int(row["units_sold"]),
                product_count=int(row["product_count"]),
                margin_pct=round(float(row["margin_pct"]), 1)
            ))
        return results

    def get_business_alerts(self) -> List[BusinessAlert]:
        """
        Dynamically detects stock risks, demand changes, and statistical sales anomalies.
        """
        alerts: List[BusinessAlert] = []
        enriched = self.get_enriched_products()
        orders = self.orders_df.copy()

        # 1. Out of stock products
        out_of_stock = [p for p in enriched if p["stock_status"] == "Out of Stock"]
        for p in out_of_stock:
            alerts.append(BusinessAlert(
                id=f"alert-oos-{p['product_id']}",
                alert_type="out_of_stock",
                severity="danger",
                title=f"Stockout: {p['name']}",
                description=f"{p['name']} ({p['category']}) has 0 units in stock. Customers cannot place orders.",
                product_id=p["product_id"],
                product_name=p["name"],
                metric_value="0 units",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M")
            ))

        # 2. Critical stock with increasing/stable demand
        critical = [p for p in enriched if p["stock_status"] == "Critical"]
        for p in critical:
            alerts.append(BusinessAlert(
                id=f"alert-crit-{p['product_id']}",
                alert_type="critical_stock",
                severity="warning",
                title=f"Critical Stock: {p['name']}",
                description=f"Only {p['stock']} units left. Daily demand is {p['avg_daily_sales']} units/day (~{p['stock_coverage_days']} days coverage).",
                product_id=p["product_id"],
                product_name=p["name"],
                metric_value=f"{p['stock']} units left",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M")
            ))

        # 3. High Demand Spikes
        increasing = [p for p in enriched if p["demand_trend"] == "Increasing" and p["units_sold"] > 10]
        for p in increasing[:2]:
            alerts.append(BusinessAlert(
                id=f"alert-demand-spike-{p['product_id']}",
                alert_type="demand_spike",
                severity="info",
                title=f"Surging Demand: {p['name']}",
                description=f"Recent sales surged over the prior 7 days ({p['sales_recent_7d']} vs {p['sales_prev_7d']} units). Consider increasing safety stock.",
                product_id=p["product_id"],
                product_name=p["name"],
                metric_value=f"+{p['sales_recent_7d'] - p['sales_prev_7d']} units",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M")
            ))

        # 4. Overstock / Tied up capital
        overstocked = [p for p in enriched if p["stock_status"] == "Overstock"]
        for p in overstocked[:2]:
            capital = round(p["stock"] * p["cost"], 2)
            alerts.append(BusinessAlert(
                id=f"alert-overstock-{p['product_id']}",
                alert_type="overstock",
                severity="warning",
                title=f"Excess Inventory: {p['name']}",
                description=f"{p['stock']} units currently held with >90 days of sales coverage. ₹{capital:,.2f} in working capital is tied up.",
                product_id=p["product_id"],
                product_name=p["name"],
                metric_value=f"₹{capital:,.0f} tied up",
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M")
            ))

        # 5. Statistical Anomaly Detection on Daily Revenue
        if not orders.empty and orders["order_date"].notna().any():
            daily = orders.groupby(orders["order_date"].dt.strftime("%Y-%m-%d"))["total_line_revenue"].sum()
            if len(daily) >= 7:
                mean_rev = daily.mean()
                std_rev = daily.std() if daily.std() > 0 else 1.0
                
                # Check recent 3 days for statistical anomalies (> 2.0 std)
                recent_days = daily.tail(3)
                for d_str, val in recent_days.items():
                    z_score = (val - mean_rev) / std_rev
                    if z_score > 1.8:
                        alerts.append(BusinessAlert(
                            id=f"alert-rev-spike-{d_str}",
                            alert_type="revenue_anomaly",
                            severity="success",
                            title=f"Sales Spike on {d_str}",
                            description=f"Daily revenue reached ₹{val:,.2f}, significantly outperforming the 30-day baseline mean (₹{mean_rev:,.2f}).",
                            metric_value=f"+{((val - mean_rev) / mean_rev * 100):.1f}% vs avg",
                            created_at=datetime.now().strftime("%Y-%m-%d %H:%M")
                        ))
                    elif z_score < -1.8:
                        alerts.append(BusinessAlert(
                            id=f"alert-rev-drop-{d_str}",
                            alert_type="revenue_anomaly",
                            severity="danger",
                            title=f"Revenue Drop on {d_str}",
                            description=f"Daily revenue dipped to ₹{val:,.2f} (baseline: ₹{mean_rev:,.2f}). Investigate traffic and promotional channel changes.",
                            metric_value=f"-{abs((val - mean_rev) / mean_rev * 100):.1f}% vs avg",
                            created_at=datetime.now().strftime("%Y-%m-%d %H:%M")
                        ))

        return alerts

    def get_system_status(self, gemini_configured: bool = False, model_name: str = "gemini-3.8-flash") -> SystemStatus:
        enriched = self.get_enriched_products()
        orders = self.orders_df.copy()
        
        last_date = orders["order_date"].max() if not orders.empty and orders["order_date"].notna().any() else datetime.now()
        last_date_str = last_date.strftime("%Y-%m-%d") if hasattr(last_date, "strftime") else str(last_date)

        return SystemStatus(
            last_data_update=last_date_str,
            historical_orders_count=len(orders),
            total_products_count=len(enriched),
            latest_analysis_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            gemini_configured=gemini_configured,
            gemini_model=model_name
        )

    def get_product_sales_history(self, product_id: str) -> List[Dict[str, Any]]:
        orders = self.orders_df[self.orders_df["product_id"].str.upper() == product_id.upper()].copy()
        if orders.empty:
            return []
        
        daily = orders.groupby(orders["order_date"].dt.strftime("%Y-%m-%d")).agg(
            units=("quantity", "sum"),
            revenue=("total_line_revenue", "sum")
        ).reset_index().rename(columns={"order_date": "date"}).sort_values("date")
        
        return daily.to_dict(orient="records")

    def ingest_orders_csv(self, uploaded_df: pd.DataFrame, append: bool = True) -> int:
        with self._lock:
            required_cols = {"order_id", "product_id", "quantity", "unit_price", "order_date"}
            missing = required_cols - set(uploaded_df.columns)
            if missing:
                raise ValueError(f"Uploaded orders CSV missing required columns: {missing}")

            cleaned = uploaded_df.copy()
            for field in ("order_id", "product_id"):
                cleaned[field] = cleaned[field].fillna("").astype(str).str.strip()
                if cleaned[field].eq("").any():
                    raise ValueError(f"Every order line must include a {field}.")
            cleaned["quantity"] = pd.to_numeric(cleaned["quantity"], errors="coerce")
            cleaned["unit_price"] = pd.to_numeric(cleaned["unit_price"], errors="coerce")
            cleaned["order_date"] = pd.to_datetime(cleaned["order_date"], errors="coerce")
            quantities = cleaned["quantity"]
            prices = cleaned["unit_price"]
            if not (np.isfinite(quantities) & quantities.gt(0) & quantities.mod(1).eq(0)).all():
                raise ValueError("Order quantities must be positive whole numbers.")
            if not (np.isfinite(prices) & prices.ge(0)).all():
                raise ValueError("Order prices must be numeric and non-negative.")
            if cleaned["order_date"].isna().any():
                raise ValueError("Order dates must be valid calendar dates.")
            cleaned["quantity"] = quantities.astype(int)
            cleaned["total_line_revenue"] = cleaned["quantity"] * prices
            if "customer_region" not in cleaned.columns:
                cleaned["customer_region"] = "Online Store"

            combined = pd.concat([self.orders_df, cleaned], ignore_index=True) if append else cleaned
            combined = combined.drop_duplicates(subset=["order_id", "product_id"], keep="last")
            save_df = combined.copy()
            save_df["order_date"] = save_df["order_date"].dt.strftime("%Y-%m-%d")
            temporary = f"{self.orders_csv_path}.tmp"
            save_df.to_csv(temporary, index=False)
            os.replace(temporary, self.orders_csv_path)
            self.orders_df = combined
            return len(cleaned)

# Global singleton instance
analytics_service = AnalyticsService()
