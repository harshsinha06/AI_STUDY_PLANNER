import os
from typing import Any

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field


load_dotenv()

app = FastAPI(title="WhatsApp MCP Server", version="1.0.0")

PROTOCOL_VERSION = "2024-11-05"
DEFAULT_TOOL_NAME = "send_whatsapp_message"


class JsonRpcRequest(BaseModel):
    jsonrpc: str = Field(..., description="Expected value: 2.0")
    id: int | str | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


def _auth_guard(authorization: str | None) -> None:
    required_token = os.getenv("MCP_SERVER_AUTH_TOKEN", "").strip()
    if not required_token:
        return

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")

    incoming = authorization.removeprefix("Bearer ").strip()
    if incoming != required_token:
        raise HTTPException(status_code=401, detail="Invalid bearer token.")


def _jsonrpc_ok(request_id: int | str | None, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _jsonrpc_error(
    request_id: int | str | None,
    code: int,
    message: str,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"code": code, "message": message}
    if data:
        payload["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": payload}


def _send_via_twilio(to_number: str, message: str) -> dict[str, Any]:
    account_sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    from_whatsapp = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()
    timeout = int(os.getenv("MCP_WHATSAPP_TIMEOUT_SEC", "12"))

    if not (account_sid and auth_token and from_whatsapp):
        raise ValueError(
            "Twilio not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM."
        )

    response = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
        data={"From": from_whatsapp, "To": to_number, "Body": message},
        auth=(account_sid, auth_token),
        timeout=timeout,
    )
    if not response.ok:
        raise RuntimeError(f"Twilio API error: {response.status_code} {response.text}")

    body = response.json()
    return {
        "status": body.get("status", "queued"),
        "sid": body.get("sid"),
        "to": to_number,
    }


def _call_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    configured_tool_name = os.getenv("MCP_WHATSAPP_TOOL_NAME", DEFAULT_TOOL_NAME).strip()
    if tool_name != configured_tool_name:
        raise ValueError(f"Unsupported tool '{tool_name}'. Expected '{configured_tool_name}'.")

    to_number = str(arguments.get("to", "")).strip() or os.getenv("MCP_WHATSAPP_TO", "").strip()
    message = str(arguments.get("message", "")).strip()
    if not to_number:
        raise ValueError("Missing 'to' and MCP_WHATSAPP_TO is not configured.")
    if not message:
        raise ValueError("Missing required 'message'.")

    twilio_result = _send_via_twilio(to_number=to_number, message=message)
    return {
        "content": [
            {
                "type": "text",
                "text": f"WhatsApp message accepted. SID={twilio_result.get('sid')}",
            }
        ],
        "isError": False,
        "meta": twilio_result,
    }


@app.post("/mcp")
def handle_mcp_call(payload: JsonRpcRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _auth_guard(authorization)
    request_id = payload.id

    if payload.jsonrpc != "2.0":
        return _jsonrpc_error(request_id, -32600, "Invalid Request: jsonrpc must be '2.0'.")

    try:
        if payload.method == "initialize":
            return _jsonrpc_ok(
                request_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "whatsapp-mcp-server", "version": "1.0.0"},
                },
            )

        if payload.method == "tools/list":
            tool_name = os.getenv("MCP_WHATSAPP_TOOL_NAME", DEFAULT_TOOL_NAME).strip()
            return _jsonrpc_ok(
                request_id,
                {
                    "tools": [
                        {
                            "name": tool_name,
                            "description": "Send a WhatsApp message using Twilio.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "to": {"type": "string"},
                                    "message": {"type": "string"},
                                },
                                "required": ["message"],
                            },
                        }
                    ]
                },
            )

        if payload.method == "tools/call":
            tool_name = str(payload.params.get("name", "")).strip()
            arguments = payload.params.get("arguments", {})
            if not isinstance(arguments, dict):
                return _jsonrpc_error(request_id, -32602, "Invalid params: arguments must be an object.")
            result = _call_tool(tool_name=tool_name, arguments=arguments)
            return _jsonrpc_ok(request_id, result)

        return _jsonrpc_error(request_id, -32601, f"Method not found: {payload.method}")
    except ValueError as exc:
        return _jsonrpc_error(request_id, -32602, "Invalid params", {"reason": str(exc)})
    except Exception as exc:
        return _jsonrpc_error(request_id, -32000, "Server error", {"reason": str(exc)})

