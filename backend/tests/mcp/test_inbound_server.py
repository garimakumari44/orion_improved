from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.mcp.server.server import create_server, AuthenticatedMcpTransport

VALID = {"Authorization":"Bearer fixture-token", "Accept":"application/json, text/event-stream",
         "Origin":"http://localhost:3000"}
INIT = {"jsonrpc":"2.0","id":1,"method":"initialize",
        "params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}


@pytest.fixture
def mcp_client():
    calls=[]
    async def execute(name, **kwargs):
        calls.append((name, kwargs))
        return {"success":True,"data":{"results":[{"name":"Fixture Company"}]}}
    async def authenticate(token):
        return token == "fixture-token"
    server = create_server(execute)
    @asynccontextmanager
    async def lifespan(app):
        async with server.session_manager.run():
            yield
    app = FastAPI(lifespan=lifespan)
    app.add_route("/api/mcp", AuthenticatedMcpTransport(server, authenticate, {"http://localhost:3000"}), methods=["POST","GET","DELETE"])
    with TestClient(app) as client:
        yield client, calls


def send(client, method, params=None):
    body={"jsonrpc":"2.0","id":2,"method":method}
    if params is not None: body["params"]=params
    response=client.post("/api/mcp",headers=VALID,json=body)
    assert response.status_code==200, response.text
    return response.json()


def test_discovery_and_call(mcp_client):
    client,calls=mcp_client
    assert client.post("/api/mcp",headers=VALID,json=INIT).status_code==200
    listed=send(client,"tools/list")["result"]["tools"]
    assert {t["name"] for t in listed}=={"search_catalog_companies","check_claim_passage"}
    result=send(client,"tools/call",{"name":"search_catalog_companies","arguments":{"query":"ACME","limit":3}})
    assert not result["result"].get("isError")
    assert "Fixture Company" in str(result)
    assert calls==[("catalog_company_search", {"params":{"query":"ACME","limit":3}})]
    verification=send(client,"tools/call",{"name":"check_claim_passage","arguments":{"claim":"Acme revenue increased by 12% year over year","passage":"Acme revenue declined by 12% year over year","source_url":"https://example.com"}})
    assert "conflicting" in str(verification)


def test_authorization_and_origin(mcp_client):
    client,calls=mcp_client
    assert client.post("/api/mcp",json=INIT).status_code==401
    assert client.post("/api/mcp",headers={**VALID,"Authorization":"Bearer bad"},json=INIT).status_code==401
    assert client.post("/api/mcp",headers={**VALID,"Origin":"https://evil.example"},json=INIT).status_code==403
    assert not calls


def test_invalid_arguments_and_unlisted_tool(mcp_client):
    client,calls=mcp_client
    for name,args in [("search_catalog_companies",{"query":"%","limit":100}),("arbitrary_tool",{})]:
        result=send(client,"tools/call",{"name":name,"arguments":args})
        assert result.get("error") or result.get("result",{}).get("isError")
    assert not calls
