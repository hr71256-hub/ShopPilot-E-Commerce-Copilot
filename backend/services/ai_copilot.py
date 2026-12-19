"""
ShopPilot AI Copilot Service
Powered by LangChain and ChatGoogleGenerativeAI (gemini-3.8-flash).
Adheres strictly to the architecture:
User Query -> Pre-computed Pandas Context -> LangChain Prompt Template ->
Gemini 3.8 Flash -> Structured Output -> Pydantic Validation -> FastAPI Service Layer.
"""

import os
import json
import logging
import re
from typing import Dict, Any, List, Optional
from pathlib import Path
from dotenv import load_dotenv

from backend.models import ShopPilotAIResponse
from backend.services.analytics import analytics_service
from backend.services.inventory import inventory_service
from backend.services.catalog_search import catalog_search
from backend.services.query_engine import QueryEngine

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
logger = logging.getLogger(__name__)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


class AICopilotService:
    def __init__(self):
        self.model_name = GEMINI_MODEL
        self.llm = None
        api_key = os.getenv("GOOGLE_API_KEY", "").strip()
        if api_key and api_key not in {"your_gemini_api_key_here", "your_actual_gemini_api_key_here"}:
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI

                self.llm = ChatGoogleGenerativeAI(
                    model=self.model_name,
                    google_api_key=api_key,
                    temperature=0.1,
                    timeout=30,
                    max_retries=0,
                )
            except Exception as exc:
                logger.warning("Gemini initialization failed (%s).", type(exc).__name__)

        self.query_engine = QueryEngine(self.llm)

    def is_configured(self) -> bool:
        return self.llm is not None

    def is_semantic_active(self) -> bool:
        return catalog_search.is_available()

    def semantic_search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        return catalog_search.search(query, top_k=top_k)

    def process_query(self, query, active_filters=None, filtered_product_ids=None, history=None):
        products = analytics_service.get_enriched_products()
        return self.query_engine.answer(query.strip(), products, filtered_product_ids, history)

    def generate_business_summary(self) -> ShopPilotAIResponse:
        """
        Generates structured executive summary of store performance.
        """
        kpis = analytics_service.get_dashboard_kpis()
        categories = analytics_service.get_category_performance()
        all_prods = analytics_service.get_enriched_products()

        top_cat = categories[0].category if categories else "General"
        critical_count = sum(1 for p in all_prods if p["stock_status"] in ["Critical", "Out of Stock"])
        surging_count = sum(1 for p in all_prods if p["demand_trend"] == "Increasing")
        at_risk = [p for p in all_prods if p["stock_status"] in {"Critical", "Out of Stock", "Low Stock"}]
        priority = sorted(at_risk, key=lambda p: (-p["avg_daily_sales"], p["stock"]))[:3]
        priority_names = ", ".join(f"{p['name']} ({p['stock']} in stock)" for p in priority)
        next_step = f"Prioritize replenishment for {priority_names}." if priority else "No products currently need replenishment."

        explanation = (
            "## 📊 Executive Business Summary\n\n"
            f"- **Revenue & Momentum**: Total revenue stands at **₹{kpis.total_revenue:,.2f}** ({kpis.revenue_growth_pct:+.1f}% growth over prior period) with **{kpis.total_orders} orders**.\n"
            f"- **Category Leader**: **{top_cat}** generated the most revenue.\n"
            f"- **Inventory Health**: **{critical_count} products** currently require replenishment attention ({kpis.out_of_stock_count} out of stock).\n"
            f"- **Demand Signals**: **{surging_count} products** exhibit statistically increasing demand velocity over the past 7 days.\n"
            f"- **Total Inventory Asset Value**: Currently holding **₹{kpis.inventory_value:,.2f}** in warehouse inventory.\n\n"
            "### 🎯 Recommended Strategic Actions\n\n"
            f"{next_step}"
        )

        return ShopPilotAIResponse(
            intent="business_summary",
            explanation=explanation,
            suggested_followups=[
                "Which products should I restock first?",
                "Show all out-of-stock products",
                "What should I focus on today?"
            ]
        )

# Global singleton instance
ai_copilot_service = AICopilotService()
