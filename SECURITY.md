# Security boundary

This project intentionally does not expose arbitrary shell execution, unrestricted Docker socket access, database mutation, or arbitrary file writes. Do not change that by simply running the MCP process as root.

Before production use:
- Prefer OAuth 2.1 authorization code + PKCE or an identity provider for interactive client connections.
- Use separate credentials/scopes for read and write operations.
- Keep the MCP service unprivileged.
- Put privileged operations behind narrowly scoped helper services and explicit approvals.
- Back up databases and deployment targets before enabling mutation tools.
- Review audit logs and rotate credentials.
