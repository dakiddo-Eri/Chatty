import asyncio
import json
import hashlib
import sys
import websockets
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

def get_user_color(username: str) -> str:
    idx = int(hashlib.md5(username.encode()).hexdigest(), 16) % len(USER_COLORS)
    return USER_COLORS[idx]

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

    async def connect_to_server(self) -> None:
        log = self.query_one("#chat-log", RichLog)
        try:
            async with websockets.connect(self.uri) as ws:
                self.ws = ws
                await ws.send(json.dumps({"type": "join", "username": self.username}))
                async for raw in ws:
                    data = json.loads(raw)
                    msg_type = data.get("type")

                    if msg_type == "chat":
                        sender = escape(str(data["user"]))
                        color = get_user_color(sender)
                        text = data["text"]
                        text = escape(text)

                        if f"@{self.username}" in text:
                            text = text.replace(
                                f"@{self.username}",
                                f"[bold #13111c on #f1fa8c] @{self.username} [/]"
                            )

                        log.write(
                            f"[#6272a4]{data['time']}[/]"
                            f"[bold {color}]<{sender}>[/]"
                            f"[#f8f8f2]{text}[/]"
                        )

                    elif msg_type == "system":
                        log.write(
                            f"[#6272a4]{data['time']}[/]"
                            f"[#f8f8f2]{escape(str(data['text']))}[/]"
                        )

                    elif msg_type == "users":
                        sidebar = self.query_one("#sidebar", Static)
                        chat_log = self.query_one("#chat-log", RichLog)
                        chat_log.border_title = f"💬 #{data['room'].upper()}"

                        colored_users = []
                        for u in data["users"]:
                            u_color = get_user_color(u)
                            you_tag = " [dim #f1fa8c](you)[/]" if u == self.username else ""
                            colored_users.append(f"[bold {u_color}]• {escape(str(u))}[/]{you_tag}")

                        user_list = "\n".join(colored_users)
                        sidebar.update(
                            f"[bold #50fa7b]#{data['room']}[/]\n"
                            f"[#6272a4]{'-' * 18}[/]\n"
                            f"[bold #ff79c6]ONLINE ({len(data['users'])}):[/]\n"
                            f"{user_list}"
                        )

        except Exception as e:
            log.write(f"[bold #ff5555]x Disconnected from Chatty server: {e}[/]")

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        if text and self.ws:
            await self.ws.send(json.dumps({"type": "chat", "text": text}))

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else input("Enter your Chatty username: ")
    app = ChattyApp(username=name)
    app.run()