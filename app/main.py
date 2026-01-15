from fastapi import FastAPI
from app.api import pipeline
from app.core.database import engine, Base

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Multi-Agent Molecule Design System",
    description="Multi-Agent system to automate the process of designing and screening chemical molecules",
    version="1.0.0"
)

# Include routers
app.include_router(pipeline.router)


@app.get("/")
async def root():
    return {
        "message": "Multi-Agent Molecule Design System API",
        "version": "1.0.0",
        "endpoints": {
            "run_pipeline": "/v1/pipeline/run",
            "get_status": "/v1/pipeline/status/{job_id}",
            "get_results": "/v1/pipeline/results/{job_id}"
        }
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}

