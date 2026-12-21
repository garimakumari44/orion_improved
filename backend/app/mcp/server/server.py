"""Inbound stateless MCP transport for TensorPass's browser-side tool client."""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from mcp.types import ToolAnnotations
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from app.agents.critic.verification import VerificationEngine

logger = logging.getLogger(__name__)


def create_server(execute: Callable[..., Awaitable[Any]]) -> FastMCP:
    # The explicit AuthenticatedMcpTransport below enforces exact origin checks
    # and bearer authentication before the SDK receives ANY HTTP request.
    server = FastMCP("Orion research tools", stateless_http=True, json_response=True,
                     transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    async def search_catalog_companies(
        query: Annotated[str, Field(min_length=2, max_length=100)],
        limit: Annotated[int, Field(ge=1, le=10)] = 5,
    ) -> dict:
        """Find cached company identities and metadata. Returns no fresh financial facts."""
        if len(query.strip()) < 2 or any(c in query for c in "%_\\"):
            raise ValueError("Enter a company name or ticker without wildcard characters.")
        try:
            raw = await asyncio.wait_for(execute("catalog_company_search", params={"query":query.strip(), "limit":limit}), timeout=15)
            result = raw.to_dict() if hasattr(raw, "to_dict") else raw
            if not isinstance(result, dict) or not result.get("success") or not isinstance(result.get("data"), dict):
                raise ValueError("Lookup failed")
            data = result["data"]
            encoded = json.dumps(data, default=str)
            if len(encoded.encode("utf-8")) > 24000:
                raise ValueError("Result too large")
            return data
        except Exception:
            logger.warning("MCP catalog lookup failed")
            raise ValueError("Catalog lookup unavailable; retry later.") from None

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
    async def check_claim_passage(
        claim: Annotated[str, Field(min_length=1, max_length=1000)],
        passage: Annotated[str, Field(min_length=1, max_length=6000)],
        source_url: Annotated[str, Field(min_length=1, max_length=2048)],
    ) -> dict:
        """Check the supplied passage against a claim, not whether the source or claim is true."""
        result = await VerificationEngine().verify([{"text":claim, "evidence":[{"url":source_url,"passage":passage}]}])
        return {**result["results"][0], "source_authenticity_checked": False, "verification_version":result["verification_version"]}

    # Initialize the session manager before it is run by the parent lifespan.
    server.streamable_http_app()
    return server


class AuthenticatedMcpTransport:
    """ASGI adapter: every MCP message is checked against the Orion login."""
    def __init__(self, server: FastMCP, authenticate: Callable[[str], Awaitable[bool]], allowed_origins: set[str]):
        self.server = server
        self.authenticate = authenticate
        self.allowed_origins = allowed_origins

    async def __call__(self, scope, receive, send):
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is not None and origin not in self.allowed_origins:
            await JSONResponse({"error":"Origin not allowed"}, status_code=403)(scope, receive, send)
            return
        authorization = headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        valid = False
        if scheme.lower() == "bearer" and token and len(token) <= 8192:
            try:
                valid = await self.authenticate(token)
            except Exception:
                logger.warning("MCP authentication unavailable")
                await JSONResponse({"error":"Authentication unavailable"}, status_code=503)(scope, receive, send)
                return
        if not valid:
            await JSONResponse({"error":"Valid Orion login required"}, status_code=401,
                               headers={"WWW-Authenticate":"Bearer"})(scope, receive, send)
            return
        await self.server.session_manager.handle_request(scope, receive, send)
