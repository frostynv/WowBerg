"""FastAPI application entrypoint for WowBerg."""

from fastapi import FastAPI
from wowberg.logger import LogService


def run_api() -> FastAPI:
    """Create the WowBerg HTTP application.

    Returns:
        FastAPI: Application with the health endpoint registered.
    """
    

    app = FastAPI(title="WowBerg API", version="0.1.0")

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Report whether the API can serve requests.

        Returns:
            dict[str, str]: Health status response.
        """
        return {"status": "ok"}

    return app


app = run_api()



if __name__ == "__main__":
    run_api()         
                
__all__ = ["run_api"]