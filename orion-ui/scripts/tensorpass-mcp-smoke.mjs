// Run only against the local fixture server, not a deployed Orion instance.
import assert from 'node:assert/strict';
import { McpToolSource } from '@tensorpass/aiconnect';
const tools = new McpToolSource('http://127.0.0.1:8766/api/mcp', 'Orion test', {
  fetch: (url, init) => {
    const headers = new Headers(init?.headers);
    headers.set('Authorization', 'Bearer fixture-token');
    headers.set('Origin', 'http://localhost:3000');
    return fetch(url, { ...init, headers });
  },
});
try {
  const discovered = await tools.listTools();
  assert.deepEqual(discovered.map(t => t.name).sort(), ['check_claim_passage','search_catalog_companies']);
  const result = await tools.callTool('search_catalog_companies', {query:'TEST', limit:1});
  assert.match(String(result), /Fixture Company/);
  const verdict = await tools.callTool('check_claim_passage', {
    claim:'Acme revenue increased by 12% year over year',
    passage:'Acme revenue fell by 12% year over year',
    source_url:'https://example.com',
  });
  assert.match(String(verdict), /conflicting/);
  console.log('PASS: actual TensorPass SDK discovered and called both fixture MCP tools.');
  process.exit(0);
} catch (error) {
  console.error(error);
  process.exit(1);
}
