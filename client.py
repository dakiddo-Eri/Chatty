import asyncio
import json
import hashlib
import sys
import websockets
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from rich.markup import escape
from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Footer, Header, Input, RichLog, Static

USER_COLORS = [
    "#ff5555", 
    "#50fa7b",
    "#8be9fd",
    "#bd93f9",
    "#ffb86c",
    "#ff79c6",
    "#f1fa8c",
]

THEMES = {
    "cyberpunk":{
        "bg": "#13111c", "panel": "#1a1626", "header": "#bd93f9",
        "sidebar": "#ff79c6", "chat": "#8be9fd", "input": "#50fa7b",
    },
    "matrix": {
        "bg": "#050f05", "panel": "#0a1f0a", "header": "#00ff41",
        "sidebar": "#008f11", "chat": "#00ff41", "input": "#adff2f",
    },
    "sunset": {
        "bg": "#1f1118", "panel": "#2b1721", "header": "#ff6e6c",
        "sidebar": "#ff9e64", "chat": "#f1fa8c", "input": "#ff79c6",
    },
    "ocean": {
        "bg": "#0b192c", "panel": "#112640", "header": "#38bdf8",
        "sidebar": "#2dd4bf", "chat": "#60a5fa", "input": "#a78bfa",
    },
}

def get_user_color(username: str) -> str:
    idx = int(hashlib.md5(username.encode()).hexdigest(), 16) % len(USER_COLORS)
    return USER_COLORS[idx]

def encrypt_for_peers(text: str, peer_keys: dict) -> str:
    aes_key = Fernet.generate_key()
    ciphertext = Fernet(aes_key).encrypt(text.encode()).decode()

    locked_keys = {}
    for user, pub_key in peer_keys.items():
        enc_key = pub_key.encrypt(
            aes_key,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        locked_keys[user] = base64.b64encode(enc_key).decode()

    blob = json.dumps({"c": ciphertext, "k": locked_keys})
    return "E2EE:" + base64.b64encode(blob.encode()).decode()

def decrypt_from_peer(payload: str, my_username: str, private_key) -> str:
    if not payload.startswith("E2EE:"):
        return payload
    try:
        blob = json.loads(base64.b64decode(payload[5:]).decode())
        if my_username not in blob["k"]:
            return "[dim #ff5555] :> Encrypted before you joined[/]"

        enc_aes_key = base64.b64decode(blob["k"][my_username])
        aes_key = private_key.decrypt(
            enc_aes_key,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        plain = Fernet(aes_key).decrypt(blob["c"].encode()).decode()
        return f"[#50fa7b]🔒[/] {escape(plain)}"
    except Exception:
        return "[dim #ff5555]:< [Decryption failed][/]"


def make_cipher(passpharse: str) -> Fernet:
    digest = hashlib.sha256(passpharse.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))

class ChattyApp(App):
    CSS = """
    Screen {
        layout: vertical;
        background: #13111c;
        color: #f8f8f2;
        }

        Header {
            background: #bd93f9;
            color: #13111c;
            text-style: bold;
        }

        Footer {
            background: #211d30;
            color: #ff79c6;
        }

        #main-area {
            height: 1fr;
            margin: 0 1;
        }

        #sidebar {
            width: 26;
            background: #1a1626;
            border: heavy #ff79c6;
            border-title-color: #ff79c6;
            border-title-style: bold;
            padding: 1;
            margin-right: 1;
            }

        #chat-log {
            width: 1fr;
            background: #1a1626;
            border: heavy #8be9fd;
            border-title-color: #8be9fd;
            border-title-style: bold;
            padding: 1;
        }

        #message-input {
            dock: bottom;
            margin: 0 1 1 1;
            background: #211d30;
            color: #f8f8f2;
            border: heavy #50fa7b;
            border-title-color: #50fa7b;
            border-title-style: bold;
        }

        #message-input:focus{
            border: heavy #f1fa8c;
            border-title-color: #f1fa8c;
        }
        """

    def __init__(self, username: str, uri: str = "ws://localhost:8765"):
        super().__init__()
        self.username = username
        self.uri = uri
        self.ws = None
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_pem = self.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()
        self.peer_keys = {username: self.private_key.public_key()}
        self.room_users = {username}

    def compose(self) -> ComposeResult:
        yield Header(show_clock = True)
        with Horizontal(id = "main-area"):
            sidebar = Static("Connecting...", id = "sidebar")
            sidebar.border_title = "Room & Users"
            yield sidebar

            chat_log = RichLog(id="chat-log", highlight=True, markup=True, wrap=True)
            chat_log.border_title = "Chatty Feed"
            yield chat_log

        msg_input = Input(placeholder="Say something or type /join <room>...", id="message-input")
        msg_input.border_title = f"✍️ {self.username}"
        yield msg_input
        yield Footer()

    def on_mount(self) -> None:
        self.title = "CHATTY :3"
        self.sub_title = f"Logged in as @{self.username}"
        self.run_worker(self.connect_to_server(), exclusive = True)

    def apply_theme(self, theme_name: str) -> None:
        log = self.query_one("#chat-log", RichLog)
        if theme_name not in THEMES:
            available = ", ".join(THEMES.keys())
            log.write(f"[bold #ffb86c]* Unknown theme. Try: {available}[/]")
            return

        t = THEMES[theme_name]
        self.screen.styles.background = t["bg"]
        self.query_one(Header).styles.background = t["header"]

        sidebar = self.query_one("#sidebar", Static)
        sidebar.styles.background = t["panel"]
        sidebar.styles.border = ("heavy", t["sidebar"])
        sidebar.styles.border_title_color = t["sidebar"]

        log.styles.background = t["panel"]
        log.styles.border = ("heavy", t["input"])
        log.styles.border_title_color = t["chat"]

        inp = self.query_one("#message-input", Input)
        inp.styles.background = t["panel"]
        inp.styles.border = ("heavy", t["input"])
        inp.styles.border_title_color = t["input"]

        log.write(f"[bold #50fa7b]* Theme switched to `{theme_name}`[/]")


    async def connect_to_server(self) -> None:
        log = self.query_one("#chat-log", RichLog)
        try:
            async with websockets.connect(self.uri) as ws:
                self.ws = ws
                await ws.send(json.dumps({"type": "join", "username": self.username}))
                await ws.send(json.dumps({"type": "pubkey", "key": self.public_pem}))
                async for raw in ws:
                    try:
                        data = json.loads(raw)
                    except json.JSONDecodeError:
                        log.write("[bold #ff5555]* Received an invalid message from the server[/]")
                        continue
                    if not isinstance(data, dict):
                        continue
                    msg_type = data.get("type")

                    if msg_type == "chat":
                        sender_value = data.get("user")
                        text_value = data.get("text")
                        if not isinstance(sender_value, str) or not isinstance(text_value, str):
                            continue
                        sender = escape(sender_value)
                        color = get_user_color(sender)
                        if text_value.startswith("E2EE:"):
                            text = decrypt_from_peer(text_value, self.username, self.private_key)
                        else:
                            text = escape(text_value)

                        safe_username = escape(str(self.username))
                        if f"@{safe_username}" in text:
                            text = text.replace(
                                f"@{safe_username}",
                                f"[bold #13111c on #f1fa8c] @{safe_username} [/]"
                            )

                        log.write(
                            f"[#6272a4]{escape(str(data.get('time', '--:--')))}[/]"
                            f"[bold {color}]<{sender}>[/]"
                            f"[#f8f8f2]{text}[/]"
                        )

                    elif msg_type == "dm":
                        dm_from = escape(str(data.get("from", "Unknown")))
                        dm_to = escape(str(data.get("to", "Unknown")))
                        dm_text_value = str(data.get("text", ""))
                        if dm_text_value.startswith("E2EE:"):
                            dm_text = decrypt_from_peer(dm_text_value, self.username, self.private_key)
                        else:
                            dm_text = escape(dm_text_value)
                        log.write(
                            f"[#6272a4]{escape(str(data.get('time', '--:--')))}[/]"
                            f"[bold #13111c on #ff79c6] DM [/]"
                            f"[bold #ff79c6]{dm_from} -> {dm_to}:[/]"
                            f"[italic #f8f8f2]{dm_text}[/]"
                        )

                    elif msg_type == "system":
                        log.write(
                            f"[#6272a4]{escape(str(data.get('time', '--:--')))}[/]"
                            f"[#f8f8f2]{escape(str(data.get('text', '')))}[/]"
                        )

                    elif msg_type == "users":
                        sidebar = self.query_one("#sidebar", Static)
                        chat_log = self.query_one("#chat-log", RichLog)
                        room = str(data.get("room", "general"))
                        users = data.get("users")
                        if not isinstance(users, list):
                            continue
                        chat_log.border_title = f"💬 #{room[:30].upper()}"

                        colored_users = []
                        for u in users:
                            if not isinstance(u, str):
                                continue
                            u_color = get_user_color(u)
                            you_tag = " [dim #f1fa8c](you)[/]" if u == self.username else ""
                            colored_users.append(f"[bold {u_color}]• {escape(str(u))}[/]{you_tag}")
                        self.room_users = set(users) | {self.username}
                        for stale_user in set(self.peer_keys) - self.room_users:
                            if stale_user != self.username:
                                del self.peer_keys[stale_user]
                        user_list = "\n".join(colored_users)
                        sidebar.update(
                            f"[bold #50fa7b]#{escape(room[:30])}[/]\n"
                            f"[#6272a4]{'-' * 18}[/]\n"
                            f"[bold #ff79c6]ONLINE ({len(colored_users)}):[/]\n"
                            f"{user_list}"
                        )

                    elif msg_type == "request_keys":
                        await ws.send(json.dumps({"type": "pubkey", "key": self.public_pem}))

                    elif msg_type == "pubkey":
                        who = data.get("user")
                        pem = data.get("key")
                        if not isinstance(who, str) or not isinstance(pem, str):
                            continue
                        try:
                            self.peer_keys[who] = serialization.load_pem_public_key(pem.encode())
                        except Exception:
                            log.write(f"[bold #ff5555]* Invalid public key from {escape(who)}[/]")

        except websockets.exceptions.ConnectionClosed as e:
            log.write(f"[bold #ff5555]x Disconnected from Chatty server: {e}[/]")
        except Exception as e:
            log.write(f"[bold #ff5555]x Disconnected from Chatty server: {e}[/]")
        finally:
            self.ws = None

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        if text.startswith("/theme"):
            parts = text.split(" ", 1)
            choice = parts[1].strip().lower() if len(parts) > 1 else ""
            if choice:
                self.apply_theme(choice)
            else:
                available = ", ".join(THEMES.keys())
                self.query_one("#chat-log", RichLog).write(
                    f"[bold #ffb86c]* Usage: /theme <theme> ({available})[/]"
                )
            return

        if not text or not self.ws:
            if not self.ws:
                log = self.query_one("#chat-log", RichLog)
                log.write("[bold #ff5555]* Not connected to the Chatty server[/]")
            return

        if text.startswith("/dm "):
            parts = text.split(" ", 2)
            if len(parts) != 3 or not parts[2].strip():
                log = self.query_one("#chat-log", RichLog)
                log.write("[bold #ffb86c]* Usage: /dm @username <message>[/]")
                return
            target = parts[1].lstrip("@")
            matched = next(
                (u for u in self.peer_keys if u.lower() == target.lower()),
                None
            )
            if not matched:
                log = self.query_one("#chat-log", RichLog)
                log.write(f"[bold #ff5555]* No encryption key found for {escape(target)}[/]")
                return
            recipients = {
                u: key for u, key in self.peer_keys.items()
                if u in (self.username, matched)
            }
            encrypted_dm = encrypt_for_peers(parts[2].strip(), recipients)
            text = f"/dm {parts[1]} {encrypted_dm}"

        elif not text.startswith("/"):
            recipients = {
                u: key for u, key in self.peer_keys.items()
                if u in self.room_users
            }
            if recipients:
                text = encrypt_for_peers(text, recipients)

        try:
            await self.ws.send(json.dumps({"type": "chat", "text": text}))
        except websockets.exceptions.ConnectionClosed as e:
            self.ws = None
            log = self.query_one("#chat-log", RichLog)
            log.write(f"[bold #ff5555]x Could not send message: {e}[/]")


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else input("Enter your Chatty username: ")
    app = ChattyApp(username=name)
    app.run()