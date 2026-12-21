"""Start the CareSight server."""
import os

from waitress import serve

from caresight.api import create_app

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    app = create_app()
    print(f"CareSight API on http://{host}:{port}", flush=True)
    serve(app, host=host, port=port, threads=8)
