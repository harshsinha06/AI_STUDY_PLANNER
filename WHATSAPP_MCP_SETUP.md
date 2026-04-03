# WhatsApp MCP Server Setup

This project includes a local MCP server at `mcp_servers/whatsapp_server.py`.

It exposes a JSON-RPC endpoint at `POST /mcp` and sends WhatsApp messages through Twilio.

## 1) Configure environment

Add these keys in your `.env`:

```env
# Existing app keys
GROQ_API_KEY=your_groq_key
JWT_SECRET_KEY=your_jwt_secret

# Twilio (required for WhatsApp sending)
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token
TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
TWILIO_WHATSAPP_TO=whatsapp:+91xxxxxxxxxx

# MCP server settings
MCP_WHATSAPP_SERVER_URL=http://127.0.0.1:9000/mcp
MCP_WHATSAPP_TOOL_NAME=send_whatsapp_message
MCP_WHATSAPP_TO=whatsapp:+91xxxxxxxxxx
MCP_WHATSAPP_TIMEOUT_SEC=12

# Optional auth between your app and MCP server
MCP_SERVER_AUTH_TOKEN=change_me_to_random_token
MCP_WHATSAPP_AUTH_TOKEN=change_me_to_random_token
```

Note:
- `MCP_SERVER_AUTH_TOKEN` is checked by the MCP server.
- `MCP_WHATSAPP_AUTH_TOKEN` is sent by your main app MCP client.
- Keep them equal if you enable auth.
- Recipient priority for reminders:
  1) User profile `whatsapp_number` (signup/profile edit)
  2) `MCP_WHATSAPP_TO` or `TWILIO_WHATSAPP_TO` fallback

## 2) Twilio WhatsApp prerequisites

For development:
- Use Twilio WhatsApp Sandbox.
- Join sandbox from your phone by sending the join code shown in Twilio Console.
- Use that same phone number as `TWILIO_WHATSAPP_TO`.

## 3) Run the MCP server

From project root:

```bash
python3 -m uvicorn mcp_servers.whatsapp_server:app --host 127.0.0.1 --port 9000 --reload
```

## 4) Run backend + frontend

Backend:

```bash
python3 -m uvicorn main:app --reload
```

Frontend:

```bash
streamlit run streamlit_app.py
```

## 5) Verify end-to-end

In Streamlit:
1. Login
2. Load or generate a plan
3. Go to **Reminders**
4. Select channel `whatsapp`
5. Click **Send Reminder**

Expected:
- API returns success in reminder delivery.
- Message arrives on your WhatsApp (through Twilio).

## 6) Troubleshooting

- `MCP WhatsApp failed: 401`  
  Token mismatch. Ensure `MCP_SERVER_AUTH_TOKEN == MCP_WHATSAPP_AUTH_TOKEN`.

- `Twilio not configured`  
  Missing Twilio env keys.

- `Twilio API error 400/401`  
  Verify account SID/auth token/from number and sandbox join status.

- No message received  
  Check Twilio Console logs for rejected deliveries.
