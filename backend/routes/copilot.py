"""
ShopPilot AI Copilot Routes
Handles conversational Q&A, structured action proposal, and confirmed execution
connected to the unified Inventory and Analytics services.
"""

from fastapi import APIRouter, HTTPException, Query

from backend.models import (
    AIQueryRequest,
    SemanticSearchRequest,
    ShopPilotAIResponse,
    ActionExecutionRequest,
    ActionExecutionResult,
    ProductDetail
)
from backend.services.ai_copilot import ai_copilot_service
from backend.services.inventory import inventory_service
from backend.services.analytics import analytics_service

router = APIRouter(prefix="/api/copilot", tags=["AI Copilot"])

@router.post("/ask", response_model=ShopPilotAIResponse)
def ask_copilot(req: AIQueryRequest):
    if not req.query or not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    
    return ai_copilot_service.process_query(
        query=req.query,
        active_filters=req.active_filters,
        filtered_product_ids=req.filtered_product_ids,
        history=[turn.model_dump() for turn in req.history],
    )

@router.post("/semantic-search")
def semantic_search_post(req: SemanticSearchRequest):
    return semantic_search_get(req.query, req.top_k or 5)


@router.get("/semantic-search")
def semantic_search_get(
    query: str = Query(max_length=2000),
    top_k: int = Query(default=5, ge=1, le=50),
):
    if not query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    results = ai_copilot_service.semantic_search(query, top_k=top_k)
    return {
        "query": query,
        "is_semantic_active": ai_copilot_service.is_semantic_active(),
        "results": results,
    }


@router.post("/summary", response_model=ShopPilotAIResponse)
def generate_summary():
    return ai_copilot_service.generate_business_summary()

@router.post("/execute", response_model=ActionExecutionResult)
def execute_action(req: ActionExecutionRequest):
    action_type = req.action_type
    payload = req.action_payload or {}
    
    # Check confirmation for destructive actions
    if action_type in ["delete_product", "batch_delete"] and not req.confirmed:
        return ActionExecutionResult(
            success=False,
            message="Operation requires explicit confirmation.",
            affected_count=0
        )

    # Execute Add Stock
    if action_type == "add_stock":
        prod_id = payload.get("product_id")
        delta = payload.get("delta")
        if not prod_id or delta is None:
            raise HTTPException(status_code=400, detail="Missing product_id or delta in payload.")
        
        updated = inventory_service.adjust_stock(prod_id, delta=int(delta))
        if not updated:
            raise HTTPException(status_code=404, detail=f"Product {prod_id} not found.")
        
        enriched = analytics_service.get_enriched_products()
        match = next((p for p in enriched if p["product_id"].upper() == prod_id.upper()), None)
        return ActionExecutionResult(
            success=True,
            message=f"Added {delta} units to '{payload.get('product_name', prod_id)}'. New stock: {updated['stock']}.",
            updated_product=ProductDetail(**match) if match else None,
            affected_count=1
        )

    # Execute Set Stock
    elif action_type == "set_stock":
        prod_id = payload.get("product_id")
        set_to = payload.get("set_to")
        if not prod_id or set_to is None:
            raise HTTPException(status_code=400, detail="Missing product_id or set_to in payload.")
        
        updated = inventory_service.adjust_stock(prod_id, set_to=int(set_to))
        if not updated:
            raise HTTPException(status_code=404, detail=f"Product {prod_id} not found.")
        
        enriched = analytics_service.get_enriched_products()
        match = next((p for p in enriched if p["product_id"].upper() == prod_id.upper()), None)
        return ActionExecutionResult(
            success=True,
            message=f"Stock for '{payload.get('product_name', prod_id)}' successfully set to {set_to} units.",
            updated_product=ProductDetail(**match) if match else None,
            affected_count=1
        )

    # Execute Change Price
    elif action_type == "change_price":
        prod_id = payload.get("product_id")
        new_price = payload.get("new_price")
        if not prod_id or new_price is None:
            raise HTTPException(status_code=400, detail="Missing product_id or new_price in payload.")
        
        updated = inventory_service.adjust_price(prod_id, new_price=float(new_price))
        if not updated:
            raise HTTPException(status_code=404, detail=f"Product {prod_id} not found.")
        
        enriched = analytics_service.get_enriched_products()
        match = next((p for p in enriched if p["product_id"].upper() == prod_id.upper()), None)
        return ActionExecutionResult(
            success=True,
            message=f"Price for '{payload.get('product_name', prod_id)}' successfully changed to ₹{float(new_price):.2f}.",
            updated_product=ProductDetail(**match) if match else None,
            affected_count=1
        )

    # Execute Delete Single Product
    elif action_type == "delete_product":
        prod_id = payload.get("product_id")
        if not prod_id:
            raise HTTPException(status_code=400, detail="Missing product_id in payload.")
        
        deleted = inventory_service.delete_product(prod_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Product {prod_id} not found.")
        
        return ActionExecutionResult(
            success=True,
            message=f"Product '{payload.get('product_name', prod_id)}' successfully deleted.",
            affected_count=1
        )

    # Execute Batch Delete
    elif action_type == "batch_delete":
        category = payload.get("category")
        deleted_count = inventory_service.batch_delete(category=category)
        return ActionExecutionResult(
            success=True,
            message=f"Deleted {deleted_count} product(s)" + (f" in category '{category}'." if category else "."),
            affected_count=deleted_count
        )

    else:
        raise HTTPException(status_code=400, detail=f"Unsupported action type: {action_type}")
