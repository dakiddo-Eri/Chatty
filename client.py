import json
import hashlib
import websockets
import base64
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from rich.markup import escape
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Input, Label, RichLog, Static

USER_COLORS = [
    "#ff5555", 
    "#50fa7b",
    "#8be9fd",
    "#bd93f9",
    "#ffb86c",
    "#ff79c6",
    "#f1fa8c",
]

CHAT_ROOM_SECRET = "chatty-shared-room-key-v1"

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

def password_to_fernet(password: str, username: str) -> Fernet:
    salt = f"chatty-vault-{username.lower()}".encode()
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return Fernet(base64.urlsafe_b64encode(key))

def generate_encrypted_keypair(username: str, password: str):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()

    vault_cipher = password_to_fernet(password, username)
    encrypted_priv = vault_cipher.encrypt(priv_pem).decode()
    return pub_pem, encrypted_priv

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
    if not payload.startswith("E2EE:") or not private_key:
        return payload
    try:
        blob = json.loads(base64.b64decode(payload[5:]).decode())
        matched_key = next((v for k, v in blob["k"].items() if k.lower() == my_username.lower()), None)
        if not matched_key:
            return "[dim #ff5555]🔒 [Not encrypted for your account][/]"

        aes_key = private_key.decrypt(
            base64.b64decode(matched_key),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        plain = Fernet(aes_key).decrypt(blob["c"].encode()).decode()
        return f"[#50fa7b]🔒[/] {escape(plain)}"

    except Exception:
        return "[dim #ff5555]🔒 [Decrypted failed][/]"

def get_user_color(username: str) -> str:
    idx = int(hashlib.md5(username.encode()).hexdigest(), 16) % len(USER_COLORS)
    return USER_COLORS[idx]

def drive_key(secret: str, salt: str = "chatty-e2ee-salt") -> Fernet:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt.encode(),
        iterations=100_100,
    )
    key = base64.urlsafe_b64encode(kdf.derive(secret.encode()))
    return Fernet(key)

def encrypt_msg(text: str, cipher: Fernet) -> str:
    token = cipher.encrypt(text.encode()).decode()
    return f"E2EE:{token}"

def decrypt_msg(payload: str, cipher: Fernet) -> str:
    if not payload.startswith("E2EE:"):
        return escape(payload)
    try:
        plain = cipher.decrypt(payload[5:].encode()).decode()
        return f"[#50fa7b]🔒[/] {escape(plain)}"
    except (InvalidToken, UnicodeDecodeError):
        return "[dim #ff5555]🔒 [Wrong passphrase or damaged message][/]"


class LoginScreen(ModalScreen):
    CSS = """
    LoginScreen {
        align: center middle;
        background: #13111c 85%;
    }
    #login-box {
        width: 48;
        height: auto;
        background: #1a1626;
        border: heavy #bd93f9;
        border-title-color: #bd93f9;
        border-title-style: bold;
        padding: 1 2;
    }
    #login-box Label {
        margin-top: 1;
        color: #8be9fd;
        text-style: bold;
    }
    #login-box Input {
        background: #211d30;
        color: #f8f8f2;
        border: tall #ff79c7;
    }
    #login-box Input:focus {
        border: tall #50fa7b;
    }
    #login-btn {
        margin-top: 2;
        width: 100%;
        background: #50fa7b;
        color: #13111c;
        text-style: bold;
    }
    """

    def compose(self) -> ComposeResult:
        box = Vertical(id="login-box")
        box.border_title = "Chatty Login / Signup"
        with box:
            yield Label("Server Adress or chatty:// Invite Code")
            yield Input(value="ws://localhost:8765", placeholder="ws://localhost:8765 or chatty://...", id="login-server")
            yield Label("Username")
            yield Input(placeholder="Enter username...", id="login-user")
            yield Label("Password (auto-creates account if new)")
            yield Input(placeholder="Enter yo password...", password=True, id="login-pass")
            yield Button("Connect & Unlock", id="login-btn")

    def on_mount(self)-> None:
        self.query_one("#login-user", Input).focus()

    def parse_server_input(self, raw: str) -> str:
        raw = raw.strip()
        if raw.startswith("chatty://"):
            try:
                raw = base64.b64decode(raw[9:].encode(), validate=True).decode("utf-8")
            except Exception:
                return ""

        if raw and not raw.startswith(("ws://", "wss://")):
            if "trycloudflare.com" in raw or "ngrok" in raw:
                raw = f"wss://{raw}"
            else:
                raw = f"ws://{raw}"
        return raw

    def submit_credentials(self) -> None:
        server = self.parse_server_input(self.query_one("#login-server", Input).value)
        user = self.query_one("#login-user", Input).value.strip()
        pw = self.query_one("#login-pass", Input).value.strip()
        if not server:
            self.app.bell()
            return
        if not user or not pw:
            self.app.bell()
            return
        if any(char.isspace() for char in user):
            self.app.bell()
            return
        self.dismiss((server, user, pw))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "login-btn":
            self.submit_credentials()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "login-server":
            self.query_one("#login-user", Input).focus()
        elif event.input.id == "login-user":
            self.query_one("#login-pass", Input).focus()
        elif event.input.id == "login-pass":
            self.submit_credentials()

            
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

    def __init__(self, username: str = "", secret: str = "", uri: str = "ws://localhost:8765"):
        super().__init__()
        self.username = username or None
        self.password = secret or None
        self.current_room = "general"
        self.online_users = []
        self.active_rooms = {"general": 1}
        self.auth_hash = (
            hashlib.sha256(f"auth:{username.lower()}:{secret}".encode()).hexdigest()
            if username and secret
            else None
        )
        self.peer_keys = {}
        self.private_key = None
        self.uri = uri
        self.ws = None
        self.cipher = drive_key(CHAT_ROOM_SECRET)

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
        msg_input.border_title = f"✍️ Chat"
        yield msg_input
        yield Footer()

    def on_mount(self) -> None:
        self.title = "Chatty :3"
        if self.username and self.password:
            self.sub_title = f"@{self.username} * {self.uri}"
            self.query_one("#message-input", Input).border_title = f"✍️ {self.username}"
            self.query_one("#message-input", Input).focus()
            self.run_worker(self.connect_to_server(), exclusive=True)
        else:
            self.push_screen(LoginScreen(), self.on_login_complete)

    def on_login_complete(self, credentials: tuple[str, str, str]) -> None:
        self.uri, self.username, self.password = credentials
        self.auth_hash = hashlib.sha256(f"auth:{self.username.lower()}:{self.password}".encode()).hexdigest()
        self.sub_title = f"@{self.username} * {self.uri}"
        self.query_one("#message-input", Input).border_title = f"✍️ {self.username}"
        self.query_one("#message-input", Input).focus()
        self.run_worker(self.connect_to_server(), exclusive=True)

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

    def update_sidebar(self) -> None:
        sidebar = self.query_one("#sidebar", Static)
        chat_log = self.query_one("#chat-log", RichLog)
        chat_log.border_title = f"💬 #{self.current_room[:30].upper()}"
        #format active rooms list
        room_lines = []
        for r_name, count in sorted(self.active_rooms.items()):
            if r_name == self.current_room:
                room_lines.append(f"[bold #50fa7b] #{escape(r_name)} ({count})[/]")
            else:
                room_lines.append(f"[#8be9fd] #{escape(r_name)} ({count})[/]")
        #format users in current room
        colored_users = []
        for u in self.online_users:
            u_color = get_user_color(u)
            you_tag = " [dim #f1fa8c](you)[/]" if u == self.username else ""
            colored_users.append(f"[bold {u_color}]• {escape(u)}[/]{you_tag}")

        sidebar.update(
            f"[bold #bd93f9]Active Rooms:[/]\n"
            + "\n".join(room_lines)
            + f"\n[#6272a4]{'-' * 20}[/]\n"
            + f"[bold #ff79c6]IN #{escape(self.current_room.upper())} ({len(colored_users)}):[/]\n"
            + "\n".join(colored_users)
        )

    def show_help(self) -> None:
        self.query_one("#chat-log", RichLog).write(
            "\n[bold #bd93f9] Chatty Commands & Shortcuts [/]\n"
            "[#6272a4]---------------------------------------[/]\n"
            "[bold #50fa7b]/join <room>[/]         Switch or create a chat room\n"
            "[bold #ff79c6]/dm @user <msg>[/]      Send a direct message to a user\n"
            "[bold #8be9fd]/invite[/]               Show this server's shareable invite code\n"
            "[bold #8be9fd]/theme <name>[/]        Switch UI theme (cyberpunk, matrix, sunset, ocean)\n"
            "[bold #ffb86c]/clear[/]               Clear your local chat screen\n"
            "[bold #f1fa8c]/help[/]                Show this help menu\n"
            "[bold #ff5555]Ctrl + Q / Ctrl + C[/]  Quit Chatty\n"
            "[#6272a4]---------------------------------------[/]\n"
        )


    async def connect_to_server(self) -> None:
        log = self.query_one("#chat-log", RichLog)
        try:
            async with websockets.connect(self.uri) as ws:
                self.ws = ws
                pub_pem, enc_priv = generate_encrypted_keypair(self.username, self.password)
                await ws.send(json.dumps({
                    "type": "join",
                    "username": self.username,
                    "auth_hash": self.auth_hash,
                    "public_key": pub_pem,
                    "encrypted_private_key": enc_priv
                }))
                async for raw in ws:
                    try:
                        data = json.loads(raw)
                    except json.JSONDecodeError:
                        log.write("[bold #ff5555]* Received an invalid message from the server[/]")
                        continue
                    if not isinstance(data, dict):
                        continue
                    msg_type = data.get("type")

                    if msg_type == "auth_error":
                        log.write(f"[bold #ff5555]x {escape(str(data.get('text', 'Authentication failed')))}[/]")
                        return

                    elif msg_type == "vault":
                        vault_cipher = password_to_fernet(self.password, self.username)
                        try:
                            priv_pem = vault_cipher.decrypt(data["encrypted_private_key"].encode())
                            self.private_key = serialization.load_pem_private_key(priv_pem, password=None)
                        except (KeyError, InvalidToken, ValueError, TypeError) as e:
                            log.write(f"[bold #ff5555]x Could not unlock your private key: {escape(str(e))}[/]")
                            return
                        peer_keys = data.get("peer_keys")
                        if isinstance(peer_keys, dict):
                            for u, pem in peer_keys.items():
                                if isinstance(u, str) and isinstance(pem, str):
                                    try:
                                        self.peer_keys[u] = serialization.load_pem_public_key(pem.encode())
                                    except ValueError:
                                        continue

                    elif msg_type == "new_peer":
                        user = data.get("user")
                        key = data.get("key")
                        if isinstance(user, str) and isinstance(key, str):
                            try:
                                self.peer_keys[user] = serialization.load_pem_public_key(key.encode())
                            except ValueError:
                                continue

                    elif msg_type == "chat":
                        sender_value = data.get("user")
                        text_value = data.get("text")
                        if not isinstance(sender_value, str) or not isinstance(text_value, str):
                            continue
                        sender = escape(sender_value)
                        color = get_user_color(sender_value)
                        text = decrypt_msg(text_value, self.cipher)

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
                        dm_text = decrypt_msg(dm_text_value, self.cipher)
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
                        users = data.get("users")
                        if isinstance(users, list):
                            self.current_room = str(data.get("room", "general"))
                            self.online_users = [u for u in users if isinstance(u, str)]
                            self.update_sidebar()

                    elif msg_type == "rooms":
                        rooms = data.get("rooms")
                        if isinstance(rooms, dict):
                            self.active_rooms = rooms
                            self.update_sidebar()

        except websockets.exceptions.ConnectionClosed as e:
            log.write(f"[bold #ff5555]x Disconnected from Chatty server: {e}[/]")
        except Exception as e:
            log.write(f"[bold #ff5555]x Disconnected from Chatty server: {escape(str(e))}[/]")
        finally:
            self.ws = None

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        if not text:
            return

        if text == "/invite":
            code = "chatty://" + base64.b64encode(self.uri.encode()).decode()
            self.query_one("#chat-log", RichLog).write(
                f"[bold #50fa7b]Share this invite code:[/] [bold #f1fa8c]{code}[/]"
            )
            return

        if text == "/password-change-skibidi67" or text.startswith("/password-change-skibidi67 "):
            parts = text.split(" ", 1)
            log = self.query_one("#chat-log", RichLog)
            if len(parts) < 2 or not parts[1].strip():
                log.write("[bold #ffb86c]* Usage: /password-change-skibidi67 <new password>[/]")
                return

            if not self.private_key or not self.ws:
                log.write("[bold #ff5555] Cannot change password right now.[/]")
                return

            new_pw = parts[1].strip() #regnerates key
            priv_pem = self.private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()
            )
            new_vault_cipher = password_to_fernet(new_pw, self.username)
            new_enc_priv = new_vault_cipher.encrypt(priv_pem).decode()
            new_auth_hash = hashlib.sha256(f"auth:{self.username.lower()}:{new_pw}".encode()).hexdigest()

            self.password = new_pw
            self.auth_hash = new_auth_hash

            await self.ws.send(json.dumps({
                "type": "change_password",
                "new_auth_hash": new_auth_hash,
                "new_encrypted_private_key": new_enc_priv
            }))
            return

        if text == "/theme" or text.startswith("/theme "):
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

        if text == "/help":
            self.show_help()
            return

        if text == "/clear":
            self.query_one("#chat-log", RichLog).clear()
            return

        if len(text) > 2000:
            self.query_one("#chat-log", RichLog).write(
                "[bold #ffb86c]* Messages are limited to 2000 characters[/]"
            )
            return

        if not self.ws:
            self.query_one("#chat-log", RichLog).write(
                "[bold #ff5555]* Not connected to the Chatty server[/]"
            )
            return

        if text == "/join" or text.startswith("/join "):
            if not text.partition(" ")[2].strip():
                self.query_one("#chat-log", RichLog).write(
                    "[bold #ffb86c]* Usage: /join <room>[/]"
                )
                return
            outgoing_text = text
        elif text == "/dm" or text.startswith("/dm "):
            parts = text.split(" ", 2)
            if len(parts) != 3 or not parts[1].lstrip("@").strip() or not parts[2].strip():
                self.query_one("#chat-log", RichLog).write(
                    "[bold #ffb86c]* Usage: /dm @username <message>[/]"
                )
                return
            encrypted_dm = encrypt_msg(parts[2].strip(), self.cipher)
            outgoing_text = f"/dm {parts[1]} {encrypted_dm}"
        elif text.startswith("/"):
            self.query_one("#chat-log", RichLog).write(
                "[bold #ffb86c]* Unknown command. Type /help for commands[/]"
            )
            return
        else:
            outgoing_text = encrypt_msg(text, self.cipher)

        try:
            await self.ws.send(json.dumps({"type": "chat", "text": outgoing_text}))
        except websockets.exceptions.ConnectionClosed as e:
            self.ws = None
            self.query_one("#chat-log", RichLog).write(
                f"[bold #ff5555]x Could not send message: {e}[/]"
            )
        except Exception as e:
            self.query_one("#chat-log", RichLog).write(
                f"[bold #ff5555]x Could not send message: {escape(str(e))}[/]"
            )


if __name__ == "__main__":
    ChattyApp().run()