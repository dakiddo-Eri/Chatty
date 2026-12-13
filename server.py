import asyncio
import json
import re
from datetime import datetime
import websockets
import sqlite3


DB = sqlite3.connect("chatty.db")
DB.execute("""
    CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY,
        auth_hash TEXT NOT NULL,
        public_key TEXT NOT NULL,
        encrypted_private_key TEXT NOT NULL
    )
""")
DB.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        room TEXT NOT NULL,
        user TEXT NOT NULL,
        text TEXT NOT NULL,
        time TEXT NOT NULL
    )
""")
DB.commit()

CLIENTS = {}
MAX_MESSAGE_LENGTH = 2000
MAX_ENCRYPTED_MESSAGE_LENGTH = 16_384

def now():
    return datetime.now().strftime("%H:%M")

def save_message(room: str, user: str, text: str, timestamp:str):
    DB.execute(
        "INSERT INTO messages (room, user, text, time) VALUES (?, ?, ?, ?)",
        (room, user, text, timestamp)
    )
    DB.commit()

async def send_history(websocket, room: str, limit: int = 30):
    cursor = DB.execute(
        "SELECT user, text, time FROM messages WHERE room = ? ORDER BY id DESC LIMIT ?",
        (room, limit)
    )
    rows = reversed(cursor.fetchall())
    for user, text, timestamp in rows:
        await websocket.send(json.dumps({
            "type": "chat",
            "user": user,
            "text": text,
            "time": timestamp
        }))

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

async def send_dm(sender_ws, sender_name: str, target_name: str, text: str):
    target_ws = None
    for ws, info in CLIENTS.items():
        if info["username"].lower() == target_name.lower():
            target_ws = ws
            break

    if not target_ws:
        await sender_ws.send(json.dumps({
            "type": "system",
            "text": f"User '{target_name}' is not online.",
            "time": now()
        }))
        return

    payload = json.dumps({
        "type": "dm",
        "from": sender_name,
        "to": CLIENTS[target_ws]["username"],
        "text": text,
        "time": now()
    })
    await sender_ws.send(payload)
    if target_ws != sender_ws:
        await target_ws.send(payload)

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
                username = data.get("username", "").strip()[:20]
                auth_hash = data.get("auth_hash", "")
                if not username or not auth_hash:
                    await websocket.close()
                    return

                row = DB.execute(
                    "SELECT auth_hash, public_key, encrypted_private_key FROM users WHERE LOWER(username) = LOWER(?)",
                    (username,)
                ).fetchone()

                if row is None: #new user registration yaya! :)
                    pub_key = data.get("public_key", "")
                    enc_priv = data.get("encrypted_private_key", "")
                    DB.execute(
                        "INSERT INTO users (username, auth_hash, public_key, encrypted_private_key) VALUES (?, ?, ?, ?)",
                        (username, auth_hash, pub_key, enc_priv)
                    )
                    DB.commit()
                else: 
                    stored_hash, pub_key, enc_priv = row
                    if auth_hash != stored_hash:
                        await websocket.send(json.dumps({
                            "type": "auth_error",
                            "text": "Wrong password for this username!"
                        }))
                        await websocket.close()
                        return

                CLIENTS[websocket]["username"] = username

                all_keys = dict(DB.execute("SELECT username, public_key FROM users").fetchall())
                await websocket.send(json.dumps({
                    "type": "vault",
                    "encrypted_private_key": enc_priv,
                    "peer_keys": all_keys
                }))

                await send_history(websocket, room)
                await broadcast(room, {
                    "type": "system",
                    "text": f"{username} joined #{room}",
                    "time": now()
                })
                await send_user_list(room)
                await broadcast(room, {"type": "new_peer", "user": username, "key": pub_key})

            elif msg_type == "chat":
                text = data.get("text", "")
                if not isinstance(text, str):
                    continue
                text = text.strip()
                encrypted_dm = (
                    text.startswith("/dm ")
                    and len(text.split(" ", 2)) == 3
                    and text.split(" ", 2)[2].startswith("E2EE:")
                )
                max_length = (
                    MAX_ENCRYPTED_MESSAGE_LENGTH
                    if text.startswith("E2EE:") or encrypted_dm
                    else MAX_MESSAGE_LENGTH
                )
                text = text[:max_length]
                if not text:
                    continue

                if text.startswith("/join "):
                    new_room = text.split(" ", 1)[1].strip().lstrip("#").lower()
                    new_room = re.sub(r"[^a-z0-9_-]", "-", new_room)[:30].strip("-")
                    if new_room and new_room != room:
                        CLIENTS[websocket]["room"] = new_room
                        await send_history(websocket, new_room)
                        await broadcast(room, {"type": "system", "text": f"{user} left #{room}", "time": now()})
                        await send_user_list(room)
                        await broadcast(new_room, {"type": "system", "text": f"{user} joined #{new_room}", "time": now()})
                        await send_user_list(new_room)
                        await broadcast(new_room, {"type": "request_keys"})

                elif text.startswith("/dm"):
                    parts = text.split(" ", 2)
                    if len(parts) < 3 or not parts[2].strip():
                        await websocket.send(json.dumps({
                            "type": "system",
                            "text": "Usage: /dm @username <message>",
                            "time": now()
                        }))
                    else:
                        target = parts[1].lstrip("@")
                        await send_dm(websocket, user, target, parts[2].strip())

                else:
                    timestamp = now()
                    save_message(room, user, text, timestamp)
                    await broadcast(room, {
                        "type": "chat",
                        "user": user,
                        "text": text,
                        "time": now()
                    })

            elif msg_type == "pubkey":
                key = data.get("key")
                if not isinstance(key, str) or not key.strip():
                    continue
                await broadcast(room, {
                    "type": "pubkey",
                    "user": user,
                    "key": key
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