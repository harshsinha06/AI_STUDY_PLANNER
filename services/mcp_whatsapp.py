import os
from typing import Any

import requests


class MCPWhatsAppError(Exception):
    """Raised when MCP WhatsApp server interaction fails."""


class MCPWhatsAppClient:
    def __init__(self) -> None:
        self.server_url = os.getenv("MCP_WHATSAPP_SERVER_URL", "").strip()
        self.tool_name = os.getenv("MCP_WHATSAPP_TOOL_NAME", "send_whatsapp_message").strip()
        self.default_to = os.getenv("MCP_WHATSAPP_TO", "").strip()
        self.auth_token = os.getenv("MCP_WHATSAPP_AUTH_TOKEN", "").strip()
        self.timeout = int(os.getenv("MCP_WHATSAPP_TIMEOUT_SEC", "12"))

        if not self.server_url:
            raise MCPWhatsAppError("MCP_WHATSAPP_SERVER_URL is not configured.")

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _rpc_call(self, method: str, params: dict[str, Any], request_id: int) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params,
        }
        response = requests.post(
            self.server_url,
            headers=self._headers(),
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        body = response.json()
        if "error" in body:
            raise MCPWhatsAppError(f"MCP error: {body['error']}")
        return body.get("result", {})

    def send_message(self, message: str, to_number: str | None = None) -> str:
        target = (to_number or self.default_to).strip()
        if not target:
            raise MCPWhatsAppError("MCP_WHATSAPP_TO is not configured and no recipient provided.")

        self._rpc_call(
            method="initialize",
            params={
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "ai-study-planner", "version": "1.0.0"},
            },
            request_id=1,
        )
        result = self._rpc_call(
            method="tools/call",
            params={
                "name": self.tool_name,
                "arguments": {
                    "to": target,
                    "message": message,
                },
            },
            request_id=2,
        )
        return str(result) if result is not None else "Message sent via MCP."
