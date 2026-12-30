"""Start XTZ with one command."""

from __future__ import annotations

import uvicorn

from xtz.app import create_app
from xtz.brand import NAME
from xtz.config import load_settings


def main() -> None:
    settings = load_settings()
    app = create_app(settings)
    token = getattr(app.state, "generated_admin_token", None)
    print(f"{NAME} is starting on http://{settings.host}:{settings.port}", flush=True)
    if token:
        print("", flush=True)
        print("Admin token (save this now; it is not shown again):", flush=True)
        print(token, flush=True)
        print(f"Also written to {settings.token_file}", flush=True)
        print("", flush=True)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
