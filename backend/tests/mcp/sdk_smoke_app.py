"""Local mock only. Never deploy this fixture auth server."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.mcp.server.server import create_server, AuthenticatedMcpTransport

async def execute(name, **kwargs):
    return {"success": True, "data": {"results": [{"name": "Fixture Company", "ticker": "TEST"}],
                                      "source": "Test fixture only"}}

async def authenticate(token):
    return token == "fixture-token"

server = create_server(execute)

@asynccontextmanager
async def lifespan(app):
    async with server.session_manager.run():
        yield

app = FastAPI(lifespan=lifespan)
app.add_route("/api/mcp", AuthenticatedMcpTransport(server, authenticate, {"http://localhost:3000"}),
              methods=["GET", "POST", "DELETE"])
