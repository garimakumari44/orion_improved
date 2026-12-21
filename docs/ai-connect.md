# TensorPass AI Connect — Orion MVP

Official [AI Connect SDK](https://github.com/tensorpass/aiconnect), [React quickstart](https://tensorpass.app/docs/quickstart/react) and [MCP guide](https://tensorpass.app/docs/guides/mcp-tools).

## Architecture

The browser-only TensorPassChat page uses AiConnect, AiConnectProvider,
useAiChat, and McpToolSource. The visitor selects and authorizes their own AI
provider. Tool discovery and calls target the existing FastAPI application at
/api/mcp. The inbound MCP server is separate from Orion's existing outbound MCP
manager. It exposes only:

- **search_catalog_companies**: reads cached company identity records through
  the canonical ToolRouter's catalog_company_search tool and CompanyRepository.
  No provider calls, writes, or fabricated profiles. Populate an empty catalog
  using Orion's existing company search.
- **check_claim_passage**: runs the same deterministic verification service used
  by Orion's Critic Agent, with no LLM calls. It compares user-supplied text
  and does not fetch/authenticate sources.

Every MCP request requires a valid Orion access JWT and active account.
Browser origins must be listed in FRONTEND_URLS. Only approved tool names are
mapped to the router; argument limits, read-only metadata, bounded output, and
sanitized errors are applied. The token is added only to the configured Orion
MCP endpoint and is not passed to the connected AI model. Tool calls can
require user approval in the chat UI.

This does not replace the backend multi-agent LLMManager. Connecting a wallet
does not hand the server the visitor's model credentials. Do not send
confidential research to an AI provider without permission.

## Setup

1. Configure the existing PostgreSQL, backend LLM credentials and other Orion
   services as before. Set a strong persistent JWT_SECRET_KEY in backend/.env
   (at least 32 random bytes; no checked-in secret). The development fallback
   is generated in memory, so without a configured secret access tokens expire
   on backend restart. Existing tokens signed with the former embedded default
   must be renewed by signing in.
2. Set FRONTEND_URLS=http://localhost:3000 (include actual origins, e.g.
   http://127.0.0.1:3000, separated by commas).
3. In backend: install requirements, apply existing database migrations, start
   uvicorn app.main:app --reload --port 8000.
4. In orion-ui: run npm ci, then npm run dev. Set
   NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 if needed.
5. Optional: set NEXT_PUBLIC_TENSORPASS_SITE_KEY in orion-ui/.env.local for
   TensorPass web sign-in. A site key is public, not a private API key. The
   return page is /aiconnect/callback. Without a site key, AI Wallet / supported
   OpenRouter sign-in remains available.
6. Log in to Orion. Open the AI Connect sidebar item and click Discover tools.
   Connect an AI account using the SDK picker. Ask it to search the company
   catalog or check a supplied passage.

## Tests

Offline backend regression: from backend, run:

~~~bash
python -m pytest tests/mcp/test_inbound_server.py -q
~~~

Tests mock authentication and router data and exercise real Streamable HTTP
initialize, list, call, invalid arguments, auth, and origin rejection. They
are not production DB/auth integration tests.

Actual installed JS SDK smoke test (start in two terminals):

~~~bash
# backend, local-only fixture auth + data; never deploy
python -m uvicorn tests.mcp.sdk_smoke_app:app --host 127.0.0.1 --port 8766
# orion-ui
node scripts/tensorpass-mcp-smoke.mjs
~~~

The SDK test verifies discovery and both tools, without AI Wallet, model
inference, or a production login. The complete real-account handshake requires
your browser wallet or connected account.

## Remaining production work

- Live DB-backed catalog tests and actual user JWT tests.
- Live wallet/OpenRouter login and provider chat acceptance testing.
- Rate limiting, monitoring and deployment HTTPS.
- More read-only source and evidence retrieval tools after data ownership and
  actual source quality are validated.
- Background agent model routing through the browser, if required, is a
  separate job protocol and not part of this milestone.
