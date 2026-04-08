## Dify integration assets

This folder contains assets to reproduce the Dify setup for this project.

### Files

- **`openapi.yaml`**: OpenAPI schema for Dify import. Replace `servers.url` with your public API base URL (e.g. ngrok or deployed host).
- **`agent_system_prompt.txt`**: System prompt for a Budget-Aware Deep Research Agent that uses this backend.

### How to use in Dify (cloud)

1. Expose the backend API on a public HTTPS URL (ngrok, Cloudflare Tunnel, or deploy to a VM).
2. In Dify: Tools → Custom tool → OpenAPI. Import `openapi.yaml` and set `servers.url`.
3. Create an Agent app and paste `agent_system_prompt.txt` into the system prompt.
4. Test a query and verify:
   - `deep_research` tool call succeeded
   - `evidence_used` is non-empty
   - `constraints` reflects the configured budgets

