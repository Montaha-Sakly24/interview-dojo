"""Run the MCP server over stdio: `uv run python -m dojo.mcp_server`.

Configuration (environment variables, set in the MCP client's config):
    DOJO_API_URL   the API base URL (default http://localhost:8000/api/v1)
    DOJO_EMAIL     the Interview Dojo account to act as
    DOJO_PASSWORD  its password
"""

import logging
import os
import sys

import httpx

from dojo.mcp_server.api import DojoApi
from dojo.mcp_server.server import build_server

DEFAULT_API_URL = "http://localhost:8000/api/v1"


def main() -> None:
    # stdout carries the MCP protocol: logs must go to stderr.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    email, password = os.environ.get("DOJO_EMAIL"), os.environ.get("DOJO_PASSWORD")
    if not email or not password:
        sys.exit("Set DOJO_EMAIL and DOJO_PASSWORD in the MCP client configuration.")
    # LLM calls (evaluation, feedback) take seconds to a minute on a local model.
    http = httpx.AsyncClient(base_url=os.environ.get("DOJO_API_URL", DEFAULT_API_URL), timeout=300)
    build_server(DojoApi(http, email, password)).run("stdio")


if __name__ == "__main__":
    main()
