from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="BrandForge AI Service",
    version="1.0.0",
    description="Internal FastAPI service for generating brand-aligned social media posts.",
)

app.include_router(router)
