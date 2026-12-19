"""
ShopPilot Dashboard Routes
Provides complete dynamic business statistics, sales trends,
category breakdowns, product analytics, and automated business alerts.
"""

from fastapi import APIRouter
from typing import List, Dict, Any

from backend.models import (
    DashboardKPIs,
    SalesTrendPoint,
    CategoryPerformance,
    BusinessAlert,
    SystemStatus
)
from backend.services.analytics import analytics_service
from backend.services.ai_copilot import ai_copilot_service

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("/statistics", response_model=DashboardKPIs)
def get_dashboard_statistics():
    return analytics_service.get_dashboard_kpis()

@router.get("/sales", response_model=List[SalesTrendPoint])
def get_sales_trend():
    return analytics_service.get_sales_trend()

@router.get("/categories", response_model=List[CategoryPerformance])
def get_category_performance():
    return analytics_service.get_category_performance()

@router.get("/products")
def get_product_analytics() -> Dict[str, Any]:
    enriched = analytics_service.get_enriched_products()
    
    best_sellers = sorted([p for p in enriched if p["units_sold"] > 0], key=lambda x: x["units_sold"], reverse=True)[:5]
    worst_performers = sorted(enriched, key=lambda x: x["units_sold"])[:5]
    highest_revenue = sorted(enriched, key=lambda x: x["revenue"], reverse=True)[:5]
    highest_profit = sorted(enriched, key=lambda x: x["profit"], reverse=True)[:5]
    increasing_demand = [p for p in enriched if p["demand_trend"] == "Increasing"]
    declining_demand = [p for p in enriched if p["demand_trend"] == "Declining"]
    slow_moving = [p for p in enriched if p["performance"] == "Slow Moving"]
    out_of_stock = [p for p in enriched if p["stock_status"] == "Out of Stock"]

    return {
        "best_sellers": best_sellers,
        "worst_performers": worst_performers,
        "highest_revenue": highest_revenue,
        "highest_profit": highest_profit,
        "increasing_demand": increasing_demand,
        "declining_demand": declining_demand,
        "slow_moving": slow_moving,
        "out_of_stock": out_of_stock
    }

@router.get("/alerts", response_model=List[BusinessAlert])
def get_business_alerts():
    return analytics_service.get_business_alerts()

@router.get("/status", response_model=SystemStatus)
def get_system_status():
    return analytics_service.get_system_status(
        gemini_configured=ai_copilot_service.is_configured(),
        model_name=ai_copilot_service.model_name
    )
