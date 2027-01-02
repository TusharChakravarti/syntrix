from contextlib import asynccontextmanager


from fastapi import FastAPI

from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine
from app.core.neo4j import connect_neo4j, close_neo4j

from app.api.routes.health import router as health_router
from app.api.routes.users import router as user_router
from app.api.routes.organization import router as organization_router
from app.api.routes.repositories import router as repository_router
from app.api.routes.github_installations import router as github_installation_router
from app.api.routes.impact_analysis import router as impact_analysis_router
from app.api.routes.investigations import (
    router as investigation_router,
)

from app.api.routes.dependency_graph import router as dependency_graph_router

from fastapi.middleware.cors import CORSMiddleware



import logging

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app:FastAPI):
     """
    Manage database connections during application lifecycle.
    """
     try:

         async with engine.connect() as connection:
             await connection.execute(text("SELECT 1"))

         
         await connect_neo4j()

         yield
     finally:
         await close_neo4j()
         await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug= settings.debug,
    lifespan=lifespan,

)



app.include_router(health_router)
app.include_router(user_router)
app.include_router(organization_router)
app.include_router(repository_router)
app.include_router(github_installation_router)
app.include_router(impact_analysis_router)
app.include_router(dependency_graph_router)
app.include_router(investigation_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return{
        "message":"Welcome to Syntrix API",
        "status":"running"
    }


