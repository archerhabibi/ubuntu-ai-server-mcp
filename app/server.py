"""Restricted Ubuntu Server MCP. No arbitrary shell or unrestricted root access."""
from __future__ import annotations

import hmac
import json
import logging
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.routing import Route

load_dotenv()

TOKEN = os.environ.get("MCP_BEARER_TOKEN", "")
PUBLIC_HOST = os.environ.get("MCP_PUBLIC_HOST", "mcp2.88promax.ir")
BIND_HOST = os.environ.get("MCP_BIND_HOST", "127.0.0.1")
FILE_ROOTS = [Path(p).resolve() for p in os.environ.get(
    "MCP_ALLOWED_FILE_ROOTS",
    "/etc/nginx,/etc/apache2,/var/log/nginx,/var/log/apache2,/opt/apps"
).split(",") if p]
ALLOWED_SERVICES = set(os.environ.get(
    "MCP_ALLOWED_SERVICES",
    "nginx,apache2,mysql,mariadb,postgresql,redis-server"
).split(","))

logging.basicConfig(
    filename="/var/log/server-mcp/audit.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
audit = logging.getLogger("server-mcp.audit")
mcp = FastMCP("Ubuntu Server Manager")

def _audit(action: str, details: dict[str, Any]) -> None:
    audit.info("%s %s", action, json.dumps(details, ensure_ascii=False, sort_keys=True))

def _run_readonly(argv: list[str], timeout: int = 12) -> dict[str, Any]:
    """Run a fixed, argument-array command; never invokes a shell."""
    try:
        p = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout, check=False,
            env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
        )
        return {"returncode": p.returncode, "stdout": p.stdout[-12000:], "stderr": p.stderr[-3000:]}
    except FileNotFoundError:
        return {"error": f"Required command not installed: {argv[0]}"}
    except subprocess.TimeoutExpired:
        return {"error": "Command timed out"}

def _safe_path(raw: str) -> Path:
    candidate = Path(raw)
    if not candidate.is_absolute():
        raise ValueError("Path must be absolute")
    resolved = candidate.resolve(strict=True)
    if not any(resolved == root or root in resolved.parents for root in FILE_ROOTS):
        raise ValueError("Path is outside the configured read-only allowlist")
    if not resolved.is_file():
        raise ValueError("Only regular files can be read")
    if resolved.stat().st_size > 256_000:
        raise ValueError("File exceeds 256 KB read limit")
    return resolved

@mcp.tool()
def system_status() -> dict[str, Any]:
    """Return CPU, RAM, disk, uptime and load averages."""
    disk = psutil.disk_usage("/")
    vm = psutil.virtual_memory()
    result = {
        "hostname": os.uname().nodename,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "cpu_percent": psutil.cpu_percent(interval=0.4),
        "cpu_count": psutil.cpu_count(),
        "memory": {"total_bytes": vm.total, "used_bytes": vm.used, "percent": vm.percent},
        "disk_root": {"total_bytes": disk.total, "used_bytes": disk.used, "percent": disk.percent},
        "load_average": list(os.getloadavg()),
        "uptime_seconds": int(datetime.now().timestamp() - psutil.boot_time()),
    }
    _audit("system_status", {})
    return result

@mcp.tool()
def list_services() -> dict[str, Any]:
    """Show status for the configured allowlisted services only."""
    items = {}
    for service in sorted(ALLOWED_SERVICES):
        items[service] = _run_readonly(["systemctl", "is-active", service])
    _audit("list_services", {"services": sorted(ALLOWED_SERVICES)})
    return items

@mcp.tool()
def service_logs(service: str, lines: int = 80) -> dict[str, Any]:
    """Read recent journal logs for an allowlisted service; maximum 200 lines."""
    if service not in ALLOWED_SERVICES:
        raise ValueError("Service is not allowlisted")
    lines = max(1, min(int(lines), 200))
    _audit("service_logs", {"service": service, "lines": lines})
    return _run_readonly(["journalctl", "-u", service, "-n", str(lines), "--no-pager", "-o", "short-iso"])

@mcp.tool()
def read_server_file(path: str) -> dict[str, Any]:
    """Read a small text file under configured roots; this tool cannot write or delete."""
    p = _safe_path(path)
    content = p.read_text(encoding="utf-8", errors="replace")
    _audit("read_server_file", {"path": str(p)})
    return {"path": str(p), "content": content}

@mcp.tool()
def docker_overview() -> dict[str, Any]:
    """Read-only Docker overview. Returns an install hint if Docker is absent."""
    if not shutil.which("docker"):
        return {"installed": False, "message": "Docker is not installed. Install it separately, then review Docker socket access before enabling administration."}
    version = _run_readonly(["docker", "version", "--format", "{{.Server.Version}}"])
    containers = _run_readonly(["docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}"])
    _audit("docker_overview", {})
    return {"installed": True, "server_version": version, "containers": containers}

@mcp.tool()
def webserver_config_test(server: str) -> dict[str, Any]:
    """Run a configuration syntax test for nginx or apache2 only."""
    commands = {"nginx": ["nginx", "-t"], "apache2": ["apache2ctl", "configtest"]}
    if server not in commands:
        raise ValueError("server must be nginx or apache2")
    _audit("webserver_config_test", {"server": server})
    return _run_readonly(commands[server])

@mcp.tool()
def service_restart(service: str, confirmation: str) -> dict[str, Any]:
    """Restart one allowlisted service. Requires exact confirmation: RESTART <service>."""
    if service not in ALLOWED_SERVICES:
        raise ValueError("Service is not allowlisted")
    if not hmac.compare_digest(confirmation, f"RESTART {service}"):
        raise ValueError(f"Confirmation must exactly equal: RESTART {service}")
    _audit("service_restart_requested_but_disabled", {"service": service})
    return {"performed": False, "message": "Restart is disabled in the secure starter. Configure a narrowly scoped sudoers rule and a reviewed action handler before enabling."}

async def health(_request):
    return JSONResponse({"ok": True, "service": "ubuntu-server-mcp"})

class BearerAuthMiddleware:
    """Small ASGI bearer-token gate for /mcp. Health endpoint is intentionally public."""
    def __init__(self, app, token: str):
        self.app, self.token = app, token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") != "/mcp":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"authorization", b"")
        expected = b"Bearer " + self.token
        if not self.token or not hmac.compare_digest(supplied, expected):
            response = JSONResponse({"error": "Unauthorized"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
            return await response(scope, receive, send)
        return await self.app(scope, receive, send)

if not TOKEN or TOKEN.startswith("REPLACE_"):
    raise RuntimeError("Set a strong MCP_BEARER_TOKEN in /etc/server-mcp.env before starting.")

security = TransportSecuritySettings(
    allowed_hosts=[PUBLIC_HOST, f"{PUBLIC_HOST}:*"],
    allowed_origins=[f"https://{PUBLIC_HOST}"],
)
app = mcp.streamable_http_app(
    host=BIND_HOST,
    transport_security=security,
    custom_starlette_routes=[Route("/healthz", health, methods=["GET"])],
)
app.add_middleware(BearerAuthMiddleware, token=TOKEN)
