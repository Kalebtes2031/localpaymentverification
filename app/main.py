from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app.api.v1.router import api_router
from app.core.config import get_settings

SCALAR_HTML = """<!doctype html>
<html>
  <head>
    <title>{title} — API Reference</title>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
  </head>
  <body>
    <script
      id="api-reference"
      data-url="/openapi.json"
      data-configuration='{{"theme":"kepler","layout":"modern","darkMode":true}}'
    ></script>
    <script src="https://cdn.jsdelivr.net/npm/@scalar/api-reference"></script>
  </body>
</html>
"""


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description=(
            "Open-source Ethiopian bank and mobile-money receipt verification API "
            "(Telebirr, Dashen Bank, CBE, Bank of Abyssinia)."
        ),
        docs_url="/swagger",
        redoc_url="/redoc",
    )

    @app.get("/docs", include_in_schema=False)
    def scalar_docs() -> HTMLResponse:
        return HTMLResponse(SCALAR_HTML.format(title=settings.APP_NAME))

    app.include_router(api_router, prefix="/v1")
    return app


app = create_app()
