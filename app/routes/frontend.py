from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory="app/templates")

router = APIRouter(tags=["frontend"])


@router.get("/search", response_class=HTMLResponse, summary="Interactive search UI")
def search_page(request: Request):
    """Serve a minimal HTML page that queries the structures API."""
    return templates.TemplateResponse("search.html", {"request": request})
