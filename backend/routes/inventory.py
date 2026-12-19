"""
ShopPilot Inventory Routes
Provides advanced multi-combinable filtering, full-text searching, sorting,
CRUD mutations, and CSV data ingestion.
"""

from typing import List, Optional
import io
import pandas as pd
from fastapi import APIRouter, HTTPException, Query, UploadFile, File

from backend.models import (
    ProductCreate,
    ProductUpdate,
    StockAdjustRequest,
    PriceAdjustRequest,
    ProductDetail,
    InventoryListResponse,
    CSVUploadResponse
)
from backend.services.inventory import inventory_service
from backend.services.analytics import analytics_service

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])

@router.get("", response_model=InventoryListResponse)
def get_inventory(
    search: Optional[str] = Query(None, description="Search by name, ID or supplier"),
    category: Optional[List[str]] = Query(None, description="Category filter (supports multiple)"),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    stock_min: Optional[int] = Query(None, ge=0),
    stock_max: Optional[int] = Query(None, ge=0),
    stock_status: Optional[str] = Query(None, description="Healthy, Low Stock, Critical, Out of Stock, Overstock, or In Stock"),
    demand_trend: Optional[str] = Query(None, description="Increasing, Stable, Declining"),
    performance: Optional[str] = Query(None, description="Best Seller, Average, Underperforming, Slow Moving"),
    sort_by: Optional[str] = Query("name", description="price, stock, sales, revenue, profit, date_added, name"),
    sort_order: Optional[str] = Query("asc", description="asc or desc")
):
    all_products = analytics_service.get_enriched_products()
    total_count = len(all_products)
    
    if not all_products:
        return InventoryListResponse(
            total_count=0,
            filtered_count=0,
            products=[],
            available_categories=[],
            price_min=0.0,
            price_max=0.0,
            stock_min=0,
            stock_max=0
        )

    # Compute global bounds for filters
    all_prices = [p["price"] for p in all_products]
    all_stocks = [p["stock"] for p in all_products]
    price_min = min(all_prices) if all_prices else 0.0
    price_max = max(all_prices) if all_prices else 0.0
    stock_min_bound = min(all_stocks) if all_stocks else 0
    stock_max_bound = max(all_stocks) if all_stocks else 0

    # Start filtering
    filtered = all_products

    # 1. Search filter
    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            p for p in filtered
            if q in p["name"].lower() or q in p["product_id"].lower() or q in p.get("supplier", "").lower() or q in p["category"].lower()
        ]

    # 2. Multi-category filter
    if category:
        active_cats = [c.lower() for c in category if c]
        if active_cats and "all" not in active_cats:
            filtered = [p for p in filtered if p["category"].lower() in active_cats]

    # 3. Price range filter
    if min_price is not None:
        filtered = [p for p in filtered if p["price"] >= min_price]
    if max_price is not None:
        filtered = [p for p in filtered if p["price"] <= max_price]

    # 4. Stock quantity filter
    if stock_min is not None:
        filtered = [p for p in filtered if p["stock"] >= stock_min]
    if stock_max is not None:
        filtered = [p for p in filtered if p["stock"] <= stock_max]

    # 5. Stock Status filter
    if stock_status and stock_status.lower() != "all":
        status_clean = stock_status.strip().lower()
        if status_clean == "in stock":
            filtered = [p for p in filtered if p["stock"] > 0]
        else:
            filtered = [p for p in filtered if p["stock_status"].lower() == status_clean]

    # 6. Demand Trend filter
    if demand_trend and demand_trend.lower() != "all":
        trend_clean = demand_trend.strip().lower()
        filtered = [p for p in filtered if p["demand_trend"].lower() == trend_clean]

    # 7. Performance filter
    if performance and performance.lower() != "all":
        perf_clean = performance.strip().lower()
        filtered = [p for p in filtered if p["performance"].lower() == perf_clean]

    # 8. Sorting
    reverse = (sort_order.lower() == "desc")
    sort_key_map = {
        "price": lambda x: x["price"],
        "stock": lambda x: x["stock"],
        "sales": lambda x: x["units_sold"],
        "revenue": lambda x: x["revenue"],
        "profit": lambda x: x["profit"],
        "date_added": lambda x: x.get("date_added", ""),
        "name": lambda x: x["name"].lower()
    }
    key_func = sort_key_map.get(sort_by.lower(), lambda x: x["name"].lower())
    sorted_products = sorted(filtered, key=key_func, reverse=reverse)

    categories = inventory_service.get_categories()

    return InventoryListResponse(
        total_count=total_count,
        filtered_count=len(sorted_products),
        products=[ProductDetail(**p) for p in sorted_products],
        available_categories=categories,
        price_min=price_min,
        price_max=price_max,
        stock_min=stock_min_bound,
        stock_max=stock_max_bound
    )

@router.get("/categories")
def get_categories():
    categories = inventory_service.get_categories()
    enriched = analytics_service.get_enriched_products()
    cat_counts = {}
    for cat in categories:
        cat_counts[cat] = sum(1 for p in enriched if p["category"] == cat)
    return cat_counts

@router.get("/{product_id}", response_model=ProductDetail)
def get_product(product_id: str):
    enriched = analytics_service.get_enriched_products()
    match = next((p for p in enriched if p["product_id"].upper() == product_id.upper()), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")

    history = analytics_service.get_product_sales_history(product_id)
    match["recent_sales_history"] = history
    return ProductDetail(**match)

@router.post("", response_model=ProductDetail, status_code=201)
def create_product(product: ProductCreate):
    try:
        created = inventory_service.add_product(product.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    # Refresh and return enriched
    enriched = analytics_service.get_enriched_products()
    match = next((p for p in enriched if p["product_id"] == created["product_id"]), None)
    if not match:
        raise HTTPException(status_code=500, detail="Failed to retrieve created product")
    return ProductDetail(**match)

@router.put("/{product_id}", response_model=ProductDetail)
def update_product(product_id: str, update: ProductUpdate):
    updated = inventory_service.update_product(product_id, update.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    
    enriched = analytics_service.get_enriched_products()
    match = next((p for p in enriched if p["product_id"].upper() == product_id.upper()), None)
    return ProductDetail(**match)

@router.patch("/{product_id}/stock", response_model=ProductDetail)
def adjust_product_stock(product_id: str, req: StockAdjustRequest):
    updated = inventory_service.adjust_stock(product_id, delta=req.delta, set_to=req.set_to)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    
    enriched = analytics_service.get_enriched_products()
    match = next((p for p in enriched if p["product_id"].upper() == product_id.upper()), None)
    return ProductDetail(**match)

@router.patch("/{product_id}/price", response_model=ProductDetail)
def adjust_product_price(product_id: str, req: PriceAdjustRequest):
    updated = inventory_service.adjust_price(product_id, new_price=req.new_price)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    
    enriched = analytics_service.get_enriched_products()
    match = next((p for p in enriched if p["product_id"].upper() == product_id.upper()), None)
    return ProductDetail(**match)

@router.delete("/{product_id}")
def delete_product(product_id: str):
    success = inventory_service.delete_product(product_id)
    if not success:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return {"success": True, "message": f"Product '{product_id}' successfully deleted"}

@router.post("/upload-csv", response_model=CSVUploadResponse)
async def upload_csv(file: UploadFile = File(...)):
    content = await file.read()
    
    try:
        df = pd.read_csv(io.BytesIO(content), dtype={"product_id": str, "order_id": str})
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid CSV format: {str(e)}")

    if "product_id" in df.columns and "name" in df.columns and "price" in df.columns:
        # Product catalog upload
        try:
            count = inventory_service.ingest_csv(df, append=True)
            return CSVUploadResponse(
                filename=file.filename,
                rows_ingested=count,
                message=f"Successfully imported {count} products into inventory."
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))
    elif "order_id" in df.columns and "quantity" in df.columns:
        # Orders history upload
        try:
            count = analytics_service.ingest_orders_csv(df, append=True)
            return CSVUploadResponse(
                filename=file.filename,
                rows_ingested=count,
                message=f"Successfully ingested {count} order transactions. Analytics updated."
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        raise HTTPException(
            status_code=400,
            detail="CSV does not match products schema (product_id, name, category, price, cost, stock, reorder_level) or orders schema (order_id, product_id, quantity, unit_price, order_date)."
        )
