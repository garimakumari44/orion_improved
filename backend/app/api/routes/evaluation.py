"""Read-only evaluation fixture results (no customer data)."""
from fastapi import APIRouter
from app.research_evaluation.benchmark_runner import run_benchmark

router = APIRouter(tags=["Evaluation"])

@router.get("/evaluation/verification-benchmark")
async def verification_benchmark():
    return await run_benchmark()
