"""
CodeMedic AI - Code Quality API Routes
Provides endpoints for:
- POST /api/code-quality/analyze
- POST /api/code-quality/improve
- GET  /api/code-quality/reports
- GET  /api/code-quality/reports/{report_id}
"""

import json
from starlette.concurrency import run_in_threadpool
from app.services.offline import review
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from openai import AsyncOpenAI

from app.services.code_quality import (

    save_report,
    get_previous_reports,
    get_report_by_id,
)

logger = logging.getLogger("codemedic.quality")
router = APIRouter(prefix="/api/code-quality", tags=["Code Quality Analyzer"])

# Import AI configuration getter from main
from app.config import get_ai_config


class AnalyzeRequest(BaseModel):
    use_cloud: bool = False
    code: str = Field(..., max_length=100000, description="Source code to analyze")
    language: str = Field(default="python", max_length=50, description="Programming language")
    user_id: Optional[str] = Field(default=None, max_length=80)


class ImproveRequest(BaseModel):
    code: str = Field(..., max_length=100000, description="Original source code")
    language: str = Field(default="python", max_length=50)
    issues: Optional[List[Dict[str, Any]]] = Field(default=None)


async def generate_ai_recommendations(analysis: Dict[str, Any], source_code: str, cfg=None) -> tuple[list[str], str]:
    """
    Generates tailored, concise recommendations grounded strictly in
    the static analyzer's actual findings.
    """
    if not cfg:
        # Fallback offline recommendations if AI key is absent
        recommendations = []
        for issue in analysis.get("detected_issues", [])[:4]:
            recommendations.append(f"Line {issue.get('line')}: {issue.get('title')} — {issue.get('suggested_improvement')}")
        if not recommendations:
            recommendations.append("Code demonstrates good structure and adheres to standard conventions.")
        return recommendations, 'Local'

    issues_summary = "\n".join([
        f"- [{i.get('severity')}] Line {i.get('line')}: {i.get('title')} ({i.get('explanation')})"
        for i in analysis.get("detected_issues", [])[:8]
    ]) or "No major defects found."

    prompt = f"""You are an elite code quality auditor. Review these static analysis findings:

LANGUAGE: {analysis.get('language')}
QUALITY SCORE: {analysis.get('quality_score')}/100 ({analysis.get('quality_grade')})
MAINTAINABILITY INDEX: {analysis.get('maintainability_index')}/100
ESTIMATED TIME COMPLEXITY: {analysis.get('complexity_metrics', {}).get('time_complexity')}
ESTIMATED SPACE COMPLEXITY: {analysis.get('complexity_metrics', {}).get('space_complexity')}

DETECTED ISSUES FROM ANALYZER:
{issues_summary}

CODE SAMPLE:
```python
{source_code[:1200]}
```

Provide 3 to 4 actionable, professional recommendations to optimize this code.
RULES:
1. Base your recommendations strictly on the actual analyzer findings above. Do not hallucinate or invent new metrics.
2. Be concise, concrete, and directly explain why the change improves readability, maintainability, or performance.
3. Return ONLY a valid JSON array of strings, e.g. ["Recommendation 1", "Recommendation 2", "Recommendation 3"]. Do not include markdown code fences or other prose.
"""

    try:
        client = AsyncOpenAI(
            api_key=cfg["api_key"],
            base_url=cfg["base_url"],
            timeout=float(cfg.get("timeout", 25)),
            max_retries=0
        )
        response = await client.chat.completions.create(
            model=cfg["model"],
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=600,
        )
        content = (response.choices[0].message.content or "").strip()
        # Parse JSON array
        if content.startswith("```"):
            content = content.strip("`").replace("json", "", 1).strip()
        data = json.loads(content)
        if isinstance(data, list) and data and all(isinstance(item, str) for item in data):
            return data[:5], cfg['provider']
    except Exception as exc:
        logger.warning("Using local recommendations after %s", type(exc).__name__)

    # Fallback to rule-based recommendations
    fallback = []
    for issue in analysis.get("detected_issues", [])[:4]:
        fallback.append(f"Line {issue.get('line')}: {issue.get('title')} — {issue.get('suggested_improvement')}")
    if not fallback:
        fallback.append("Code demonstrates clean structure with no critical style violations.")
    return fallback, 'Local'


@router.post("/analyze")
async def analyze_code(payload: AnalyzeRequest, request: Request):
    """
    Main endpoint to analyze code quality, complexity, issues, and AI recommendations.
    """
    code = payload.code
    if not code.strip():
        raise HTTPException(status_code=400, detail="Please provide source code to analyze.")

    lang = payload.language.lower().strip()
    if lang != "python":
        raise HTTPException(
            status_code=400,
            detail=f"Language '{payload.language}' is currently not supported. Python static analysis is available now, with Java, C/C++, and JavaScript support scheduled in future releases."
        )

    try:
        # Run deterministic static analysis
        result = await run_in_threadpool(review, code)
    except (ValueError, RecursionError) as err:
        raise HTTPException(status_code=422, detail=str(err))
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Analysis engine error: {str(err)}")

    # Generate AI recommendations
    cfg = get_ai_config(request) if payload.use_cloud else None
    ai_recs, provider = await generate_ai_recommendations(result, code, cfg)
    result['recommendation_provider'] = provider
    result["ai_recommendations"] = ai_recs

    # Save the account-owned report in the shared database
    try:
        report_id = save_report(
            source_code=code,
            language=lang,
            quality_score=result["quality_score"],
            maintainability_index=result["maintainability_index"],
            total_issues=result["total_issues"],
            analysis_data=result,
            user_id=str(request.state.user['id'])
        )
        result["report_id"] = report_id
    except Exception as exc:
        logger.error(f"Failed to save quality report: {exc}")
        result["report_id"] = None

    return result


@router.post("/improve")
async def improve_code(payload: ImproveRequest):
    """
    'Improve My Code' endpoint:
    Produces an improved, refactored version of the code that fixes detected issues,
    preserves functionality, improves readability and maintainability.
    """
    code = payload.code
    if not code.strip():
        raise HTTPException(status_code=400, detail="Please provide code to improve.")

    if payload.language.strip().lower() != "python":
        raise HTTPException(400, "Only Python is supported.")
    try:
        return (await run_in_threadpool(review, code))["repair"]
    except (ValueError, RecursionError) as err:
        raise HTTPException(422, str(err)) from err


@router.get("/reports")
def list_reports(request: Request, limit: int = 15):
    """Lists past code quality reports."""
    try:
        reports = get_previous_reports(limit=min(50, max(1, limit)), user_id=str(request.state.user['id']))
        return {"reports": reports}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Database error: {str(exc)}")


@router.get("/reports/{report_id}")
def get_report(report_id: int, request: Request):
    """Retrieves a specific code quality report by ID."""
    report = get_report_by_id(report_id)
    if not report or str(report.get('user_id')) != str(request.state.user['id']):
        raise HTTPException(status_code=404, detail=f"Report #{report_id} not found.")
    return report
