"""
ShopPilot Pydantic Data Models
Defines all domain models, request/response validation schemas,
and LangChain structured output schemas.
"""

from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


# -----------------------------------------------------------------------------
# Product & Inventory Models
# -----------------------------------------------------------------------------

class ProductBase(BaseModel):
    name: str = Field(..., description="Name of the product")
    category: str = Field(..., description="Product category (e.g. Electronics, Clothing, Footwear, etc.)")
    price: float = Field(..., gt=0, description="Selling price in INR (₹)")
    cost: float = Field(..., gt=0, description="Cost of acquisition/manufacture in INR (₹)")
    stock: int = Field(..., ge=0, description="Current stock quantity")
    supplier: str = Field(..., description="Supplier or vendor name")
    reorder_level: int = Field(..., ge=0, description="Minimum stock threshold before reorder")
    description: str = Field("", max_length=1000)
    date_added: Optional[str] = Field(None, description="Date added YYYY-MM-DD")


class ProductCreate(ProductBase):
    product_id: Optional[str] = Field(None, description="Custom or auto-generated product ID")


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = Field(None, max_length=1000)
    category: Optional[str] = None
    price: Optional[float] = Field(None, gt=0)
    cost: Optional[float] = Field(None, gt=0)
    stock: Optional[int] = Field(None, ge=0)
    supplier: Optional[str] = None
    reorder_level: Optional[int] = Field(None, ge=0)


class StockAdjustRequest(BaseModel):
    delta: Optional[int] = Field(None, description="Relative adjustment e.g. +50 or -20")
    set_to: Optional[int] = Field(None, ge=0, description="Absolute stock quantity to set")


class PriceAdjustRequest(BaseModel):
    new_price: float = Field(..., gt=0, description="New price in INR (₹)")


class ProductDetail(ProductBase):
    product_id: str
    units_sold: int = 0
    revenue: float = 0.0
    profit: float = 0.0
    profit_margin: float = 0.0
    avg_daily_sales: float = 0.0
    stock_coverage_days: float = 0.0
    demand_trend: Literal["Increasing", "Stable", "Declining"] = "Stable"
    stock_status: Literal["Healthy", "Low Stock", "Critical", "Out of Stock", "Overstock"] = "Healthy"
    performance: Literal["Best Seller", "Average", "Underperforming", "Slow Moving"] = "Average"
    recent_sales_history: Optional[List[Dict[str, Any]]] = None
    ai_insight: Optional[str] = None


class InventoryListResponse(BaseModel):
    total_count: int
    filtered_count: int
    products: List[ProductDetail]
    available_categories: List[str]
    price_min: float
    price_max: float
    stock_min: int
    stock_max: int


# -----------------------------------------------------------------------------
# Dashboard & Analytics Models
# -----------------------------------------------------------------------------

class DashboardKPIs(BaseModel):
    total_revenue: float
    total_orders: int
    total_products: int
    total_profit: float
    average_order_value: float
    inventory_value: float
    low_stock_count: int
    out_of_stock_count: int
    revenue_growth_pct: float
    order_growth_pct: float
    profit_growth_pct: float


class SalesTrendPoint(BaseModel):
    date: str
    revenue: float
    orders: int
    profit: float


class CategoryPerformance(BaseModel):
    category: str
    revenue: float
    profit: float
    units_sold: int
    product_count: int
    margin_pct: float


class BusinessAlert(BaseModel):
    id: str
    alert_type: Literal["critical_stock", "out_of_stock", "demand_spike", "demand_drop", "revenue_anomaly", "overstock", "slow_moving"]
    severity: Literal["danger", "warning", "info", "success"]
    title: str
    description: str
    product_id: Optional[str] = None
    product_name: Optional[str] = None
    metric_value: Optional[str] = None
    created_at: str


class SystemStatus(BaseModel):
    last_data_update: str
    historical_orders_count: int
    total_products_count: int
    latest_analysis_time: str
    gemini_configured: bool
    gemini_model: str


# -----------------------------------------------------------------------------
# AI Copilot Models & LangChain Structured Outputs
# -----------------------------------------------------------------------------

class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=10000)


class AIQueryRequest(BaseModel):
    query: str = Field(..., max_length=2000, description="User's natural language question or command")
    history: List[ChatTurn] = Field(default_factory=list, max_length=8)
    active_filters: Optional[Dict[str, Any]] = Field(None, description="Current UI filters applied by user")
    filtered_product_ids: Optional[List[str]] = Field(None, description="IDs of currently filtered products")


class SemanticSearchRequest(BaseModel):
    query: str = Field(..., max_length=2000, description="Query text to semantically search across catalog")
    top_k: Optional[int] = Field(5, ge=1, le=50, description="Number of results to return")


class ShopPilotAIResponse(BaseModel):
    intent: Literal[
        "analytics_qa",
        "inventory_qa",
        "recommendation",
        "business_summary",
        "update_stock",
        "set_stock",
        "change_price",
        "move_category",
        "filter_products",
        "destructive_action",
        "ambiguous_or_unknown"
    ] = Field(..., description="Determined intent of user query")
    explanation: str = Field(..., description="Natural language explanation, data breakdown, or feedback")
    action_type: Optional[str] = Field(None, description="Action code e.g. add_stock, set_stock, change_price, delete_product, apply_filter")
    action_payload: Optional[Dict[str, Any]] = Field(None, description="Validated parameters for the action")
    requires_confirmation: bool = Field(False, description="Whether explicit user confirmation is needed (e.g. destructive actions)")
    confirmation_message: Optional[str] = Field(None, description="Message displayed in confirmation dialog if requires_confirmation is true")
    suggested_followups: List[str] = Field(default_factory=list, description="3-4 relevant suggested follow-up questions or actions")


class ActionExecutionRequest(BaseModel):
    action_type: str
    action_payload: Dict[str, Any]
    confirmed: bool = False


class ActionExecutionResult(BaseModel):
    success: bool
    message: str
    updated_product: Optional[ProductDetail] = None
    affected_count: int = 1


class CSVUploadResponse(BaseModel):
    filename: str
    rows_ingested: int
    message: str

