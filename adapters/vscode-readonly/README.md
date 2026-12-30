# ProjectBrain Read-Only VS Code View (B32)

Minimal VS Code TreeView extension showing read-only **Tasks** and **Approved ADRs** for a single configured ProjectBrain project.

## Configuration
- `projectbrain.apiOrigin`: FastAPI base URL (default `http://127.0.0.1:8000`).
- `projectbrain.projectId`: Scoped project UUID.

## Security Boundaries
- Issues strictly HTTP `GET /projects/{id}` reads; never sends `POST`, mutating patches, or shell commands.
- Server membership and `PB_ENABLE_VSCODE=1` capability gating remain authoritative.
