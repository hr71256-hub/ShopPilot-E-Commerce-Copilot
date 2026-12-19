"""Regression checks for composable query execution; no cloud API needed."""
import re
import unittest
from unittest.mock import patch

from backend.services.query_engine import QueryPlan, execute_plan
from backend.services.analytics import analytics_service


class QueryExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = analytics_service.get_enriched_products()

    def result(self, groups, **options):
        plan = QueryPlan.model_validate({"groups": groups, **options})
        response = execute_plan(plan, self.catalog)
        return set(re.findall(r"PROD-\d+", response.explanation)), response.explanation

    def test_in_stock_and_low_demand(self):
        ids, text = self.result([[
            {"field":"stock","operator":"gt","value":"0"},
            {"field":"demand_level","value":"Low"},
        ]])
        values = sorted(p["sales_recent_7d"] for p in self.catalog)
        from math import ceil
        cutoff = values[ceil(len(values)/4)-1]
        expected = {p["product_id"] for p in self.catalog if p["stock"]>0 and p["sales_recent_7d"]<=cutoff}
        self.assertEqual(ids, expected)
        self.assertIn("low demand is at most", text)

    def test_volume_and_growth_are_independent(self):
        high, _ = self.result([[
            {"field":"stock","value":"0"},
            {"field":"demand_level","value":"High"},
        ]])
        growing, _ = self.result([[
            {"field":"stock","value":"0"},
            {"field":"demand_trend","value":"Increasing"},
        ]])
        self.assertEqual(high, {"PROD-026","PROD-042"})
        self.assertEqual(growing, {"PROD-004","PROD-026"})

    def test_or_and_negation(self):
        ids, _ = self.result([
            [{"field":"stock","value":"0"},{"field":"category","operator":"ne","value":"Electronics"}],
            [{"field":"price","operator":"lt","value":"500"},{"field":"stock","operator":"gt","value":"0"}],
        ])
        expected = {p["product_id"] for p in self.catalog if
                    (p["stock"]==0 and p["category"]!="Electronics") or (p["price"]<500 and p["stock"]>0)}
        self.assertEqual(ids, expected)

    def test_filtered_empty_scope_stays_empty(self):
        answer = execute_plan(QueryPlan(), self.catalog, []).explanation
        self.assertIn("No products", answer)

    def test_no_silent_top_five_truncation(self):
        ids, _ = self.result([])
        self.assertEqual(len(ids),len(self.catalog))

    def test_exact_price_boundaries(self):
        ids, _ = self.result([[{"field":"price","operator":"lt","value":"1999"}]])
        self.assertEqual(ids,{p["product_id"] for p in self.catalog if p["price"]<1999})

    def test_calendar_month_aggregation(self):
        plan = QueryPlan(action="sales",period="custom",start="2026-11-01",end="2026-11-30",group_by="total")
        answer = execute_plan(plan,self.catalog).explanation
        orders = analytics_service.orders_df
        november = orders[orders["order_date"].dt.strftime("%Y-%m")=="2026-11"]
        self.assertIn(f"{int(november['quantity'].sum())} units sold",answer)
        self.assertIn(f"{november['total_line_revenue'].sum():,.2f}",answer)

    def test_validation_rejects_invalid_dates_and_numbers(self):
        with self.assertRaises(ValueError):
            QueryPlan(period="custom",start="2026-12-31",end="2026-01-01")
        with self.assertRaises(ValueError):
            QueryPlan.model_validate({"groups":[[{"field":"stock","value":"NaN"}]]})

    def test_refresh_uses_current_stock(self):
        plan=QueryPlan(groups=[[{"field":"product_id","value":"PROD-001"}]])
        changed=[dict(p,stock=333) if p["product_id"]=="PROD-001" else p for p in self.catalog]
        self.assertIn("333 in stock",execute_plan(plan,changed).explanation)

    def test_local_compiler_keeps_all_screenshot_conditions(self):
        from backend.services.local_query import compile_query
        plan = compile_query("which of the products are in stock but have less demand", self.catalog)
        self.assertIsNotNone(plan)
        filters = {(c.field,c.operator,c.value) for c in plan.groups[0]}
        self.assertEqual(filters, {("stock","gt","0"),("demand_level","eq","Low")})

    def test_unrecognized_condition_is_deferred(self):
        from backend.services.local_query import compile_query
        self.assertIsNone(compile_query("Show out of stock products with high margin", self.catalog))
        self.assertIsNone(compile_query("Show out of stock products rated above 4.5", self.catalog))

    def test_summary_and_sales_zero_results(self):
        absent=[[{"field":"product_id","value":"MISSING"}]]
        for action in ("sales","summary"):
            result=execute_plan(QueryPlan(action=action,groups=absent),self.catalog)
            self.assertIn("0 units",result.explanation)


if __name__ == "__main__":
    unittest.main()
