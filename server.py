import asyncio
import json
from datetime import datetime
import websockets

CLIENTS = {}

def now():
    return datetime.now().strftime("%H:%M")

async def broadcast(room: str, payload: dict):
    message = json.dumps(payload)
    targets = [ws for ws, info in CLIENTS.items() if info["room"] == room]
    if targets:
        await asyncio.gather(*(ws.send(message) for ws in targets), return_exceptions=True)

async def send_user_list(room: str):
    users = sorted(
        info["username"] for info in CLIENTS.values() if info["room"] == room
    )
    await broadcast(room, {"type": "users", "users": users, "room": room})

async def handler(websocket):
    CLIENTS[websocket] = {"username": "Anonymous", "room": "general"}
    try:
        async for raw in websocket:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(data, dict):
                continue
            msg_type = data.get("type")
            user = CLIENTS[websocket]["username"]
            room = CLIENTS[websocket]["room"]

            if msg_type == "join":
                username = data.get("username", "Anonymous")
                if not isinstance(username, str):
                    username = "Anonymous"
                username = username.strip()[:20] or "Anonymous"
                CLIENTS[websocket]["username"] = username
                await broadcast(room, {
                    "type": "system",
                    "text": f"{username} joined #{room}",
                    "time": now()
                })
                await send_user_list(room)

            elif msg_type == "chat":
                text = data.get("text", "")
                if not isinstance(text, str):
                    continue
                text = text.strip()
                if not text:
                    continue

                if text.startswith("/join "):
                    new_room = text.split(" ", 1)[1].strip().lstrip("#").lower()
                    if new_room and new_room != room:
                        CLIENTS[websocket]["room"] = new_room
                        await broadcast(room, {"type": "system", "text": f"{user} left #{room}", "time": now()})
                        await send_user_list(room)
                        await broadcast(new_room, {"type": "system", "text": f"{user} joined #{new_room}", "time": now()})
                        await send_user_list(new_room)
                else:
                    await broadcast(room, {
                        "type": "chat",
                        "user": user,
                        "text": text,
                        "time": now()
                    })

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        info = CLIENTS.pop(websocket, None)
        if info:
            await broadcast(info["room"], {
                "type": "system",
                "text": f"{info['username']} disconnected",
                "time": now()
            })
            await send_user_list(info["room"])

async def main():
    async with websockets.serve(handler, "0.0.0.0", 8765):
        print("Chat server running on ws://0.0.0.0:8765")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())