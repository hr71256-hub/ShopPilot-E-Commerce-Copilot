"""
ShopPilot — AI E-commerce Business Copilot
Main FastAPI Application Entrypoint
"""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.routes import dashboard, inventory, copilot
from backend.services.inventory import inventory_service
from backend.services.analytics import analytics_service
from backend.services.ai_copilot import ai_copilot_service

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup verification
    prods = inventory_service.get_all_dataframe()
    orders = analytics_service.orders_df
    print("==================================================================")
    print("[ShopPilot] AI E-commerce Business Copilot is running!")
    print(f"[Inventory] {len(prods)} products loaded")
    print(f"[Analytics] {len(orders)} order records ingested")
    print(f"[GenAI] {ai_copilot_service.model_name if ai_copilot_service.is_configured() else 'Local catalog search and analytics; Gemini is optional.'}")
    print("==================================================================")
    yield
    print("[ShopPilot] Application shutting down.")

app = FastAPI(
    title="ShopPilot — AI E-commerce Business Copilot",
    description="Full-stack AI e-commerce analytics and inventory management platform",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(dashboard.router)
app.include_router(inventory.router)
app.include_router(copilot.router)

# Mount static frontend assets
if os.path.exists(FRONTEND_DIR):
    app.mount("/css", StaticFiles(directory=os.path.join(FRONTEND_DIR, "css")), name="css")
    app.mount("/js", StaticFiles(directory=os.path.join(FRONTEND_DIR, "js")), name="js")

    @app.get("/")
    def serve_frontend_root():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

    @app.get("/{full_path:path}")
    def serve_spa_paths(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found.")
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
