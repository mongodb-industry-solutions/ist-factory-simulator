from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from config import get_settings

router = APIRouter(tags=["system"])


_HOME_TEMPLATE = """
<!doctype html>
<html>
<head>
<title>Virtual Factory Simulator</title>
<style>
  :root {
    color-scheme: light;
  }

  * {
    box-sizing: border-box;
  }

  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    color: #0f172a;
    background: #ffffff;
  }

  .hero {
    max-width: 1040px;
    margin: 0 auto;
    padding: 4rem 1.5rem;
  }

  .hero h1 {
    margin: 0 0 1rem;
    font-size: clamp(2.2rem, 5vw, 3.4rem);
  }

  .hero p {
    max-width: 42rem;
    margin: 0 0 2rem;
    font-size: 1.05rem;
    line-height: 1.6;
    color: #334155;
  }

  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 1rem;
  }

  .card {
    display: block;
    padding: 1.5rem;
    border: 1px solid rgba(148, 163, 184, 0.45);
    border-radius: 1rem;
    background: #ffffff;
    color: inherit;
    text-decoration: none;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
  }

  .card:hover {
    transform: translateY(-2px);
    border-color: #64748b;
    box-shadow: 0 14px 30px rgba(15, 23, 42, 0.12);
  }

  .card-title {
    display: block;
    margin-bottom: 0.6rem;
    font-size: 1.15rem;
    font-weight: 700;
  }

  .card-description {
    margin: 0;
    line-height: 1.55;
    color: #475569;
  }
</style>
</head>
<body>
  <main class="hero">
    <h1>Virtual Factory Simulator</h1>
    <p>
      Choose the interface you want to use. You can inspect the API, work with the
      prototype, or open the SCADA system for active orders.
    </p>
    <section class="cards" aria-label="Available interfaces">
      <a class="card" href="/docs">
        <span class="card-title">API documentation</span>
        <p class="card-description">Open the interactive FastAPI docs and explore the available endpoints.</p>
      </a>
      <a class="card" href="/prototype">
        <span class="card-title">Prototype</span>
        <p class="card-description">Create and manage orders from the prototype interface.</p>
      </a>
      <a class="card" href="/scada">
        <span class="card-title">SCADA system</span>
        <p class="card-description">Browse active orders and open the SCADA view for a running order.</p>
      </a>
      <a class="card" href="{{ERP_WEB_URL}}" target="_blank" rel="noopener">
        <span class="card-title">ERP system</span>
        <p class="card-description">Open the Enterprise Resource Planning system for sales orders and inventory.</p>
      </a>
      <a class="card" href="{{MES_WEB_URL}}" target="_blank" rel="noopener">
        <span class="card-title">MES system</span>
        <p class="card-description">Open the Manufacturing Execution System for production tracking and quality control.</p>
      </a>
    </section>
  </main>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
def index() -> str:
    settings = get_settings()
    return _HOME_TEMPLATE.replace(
        "{{ERP_WEB_URL}}", settings.erp_web_url
    ).replace(
        "{{MES_WEB_URL}}", settings.mes_web_url
    )


@router.get("/prototype")
@router.get("/test-app")
def prototype(request: Request):
    return request.app.state.templates.TemplateResponse(
        request,
        "prototype.html",
        {"request": request},
    )


@router.get("/api/status")
def system_status(request: Request):
    try:
        return request.app.state.order_service.system_status()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
