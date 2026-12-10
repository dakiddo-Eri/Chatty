# Chatty

**Chatty** is a colorful, real-time terminal messaging platform built with Python. It features a cyberpunk-inspired TUI (Terminal User Interface),  multi-room support, live user lists, cool user name colors, and mentioning notifications.

## Features

* **Real-Time Messaging:** Low-latency communication powered by Python `asyncio` and WebSockets.
* **Vibrant TUI:** Full-screen terminal interface with neon borders, active room headers, and live clocks.
* **Multi-Room Support:** Switch between your friend's channel and very sussy channels using `/join`.
* **Live Presence:** See everyone currently online in your room in real time.
* **Smart Highlights:** Every user gets a unique, consistent color, and `@mentions` pop with high-contrast badges.

## Installation

1. **Clone or open the project directory:**
    ```bash
    cd Chatty
    ```

2. **Create and activate a virtual environment:** (or don't if you want your pc to blow up)
    * **macOS / Linux:**
    ```bash
    python3 -m venv venv
    source venv/bin/activate
    ```

    * **Windows (Powershell):**
    ```powershell
    python -m venv venv
    venv\Scripts\activate
    ```

3. **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

## Usage

You will need at least **two terminal windows**, one for the server, and one for the client. (or use your friends international server)

## 1. Start the Chatty Server
```bash
python server.py
```

The server will start listening on `ws://0.0.0.0:8765`.

### 2. Launch a Chatty Client
Open a new terminal window, activate your `venv`, and run:
```bash
python client.py yourname
```
(You are not required to put your name when running the command, you can input it later when starting the client.)

## Cool Roadmap

- [x] Core WebSocket broadcast server
- [x] Colorful stuff
- [x] Multi-room switching (`/join`)
- [x] Direct messages (`/dm @user <message>`)
- [ ] Persistent chat history
- [ ] User authencation & password stuff (posible intergration with SupaDupaSecureVault)
- [x] End-to-end room encryption
- [ ] Make joining servers very easier

## Notes

- When the server no longer responds, typing a message **WILL** crash your client in a no connection error.
- A lock will appear on all your message indicating that it has been encrypted before it was sent to the server.
- Your name can also NOT have any spaces
- Don't do illegal shart on here, I am NOT responsible for anything illegal you do or anything related to it.

## List of commands

- `/theme cooltheme67` change your theme based on ze list
- `/dm @user mesagemessagemessage` send a private message to whoever you want 

## Cool pics
comming soon!