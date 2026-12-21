# Reliability + TensorPass: implementation inventory

Base: orion_ai_reliability_v1.zip. This milestone extends existing architecture.

| Area | Files |
| --- | --- |
| Verification | backend/app/agents/evidence/verification_service.py, evidence_matching.py, agent.py; backend/app/agents/critic/verification.py, agent.py |
| Synthesis | backend/app/agents/investment_committee/agent.py |
| Benchmark | backend/app/research_evaluation/benchmark_runner.py, datasets/passage_cases.json, benchmark-results.json |
| API | backend/app/api/routes/evaluation.py, backend/app/api/router.py |
| MCP | backend/app/mcp/server/server.py, auth.py, backend/app/main.py |
| Catalog | backend/app/tools/company/catalog_lookup_tool.py, canonical backend/app/services/tool_router.py |
| Frontend | Existing dashboard page, Sidebar and Reliability page; components/evaluation/VerificationBenchmark.tsx, components/ai-connect/TensorPassChat.tsx under dashboard, app/aiconnect/callback/ |
| Security & dependencies | backend/app/core/config.py, Python requirements, frontend package manifests |
| Tests | backend/tests/research_evaluation/, backend/tests/mcp/, updated existing reliability tests, orion-ui/scripts/tensorpass-mcp-smoke.mjs |

No separate orchestration engine, AgentManager, ToolRouter, dashboard app or database schema was introduced.
