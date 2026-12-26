# Chatty

**Chatty** is a colorful, real-time terminal messaging platform built with Python. It features a cyberpunk-inspired TUI (Terminal User Interface),  multi-room support, live user lists, cool user name colors, and mentioning notifications.

## Features

* **Real-Time Messaging:** Low-latency communication powered by Python `asyncio` and WebSockets.
  
* **Vibrant TUI:** Full-screen terminal interface with neon borders, active room headers, and live clocks.
  
* **Multi-Room Support:** Switch between your friend's channel and very sussy channels using `/join`.
  
* **Live Presence:** See everyone currently online in your room in real time.
  
* **Smart Highlights:** Every user gets a unique, consistent color, and `@mentions` pop with high-contrast badges.
  
* **Cloudflared:** Cloudflared is automatically supported in the command, so no need to run some other random commands to get a public URL!

  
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

You will need at least **two terminal windows**, one for the server, and one for the client. (or use your friend's international server)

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
If omitted, the client asks for your username and account password. Room messages use a shared Chatty room key, so users with different account passwords can still read messages in the same room.

## Cool Roadmap

- [x] - Fulfilled
- [-] - Partially fullfilled
- [ ] - Not fulfilled

- [x] Core WebSocket broadcast server
- [x] Colorful stuff
- [x] Multi-room switching (`/join`)
- [x] Direct messages (`/dm @user <message>`)
- [x] Persistent chat history
- [-] User authencation & password stuff (posible intergration with SupaDupaSecureVault)
- [x] End-to-end room encryption
- [x] Make joining servers very easier
- [x] Change yo password (`/password-change-skibidi67 coolpassword1234`)
- [ ] Cache user login or smthing
- [x] Cloudflared support
- [ ] Improved UI
- [ ] Notifications

## Notes

- If the server disconnects, Chatty reports that messages cannot be delivered; restart the client to reconnect.
- A lock will appear on all your message indicating that it has been encrypted before it was sent to the server.
- Your name can also NOT have any spaces
- Don't do illegal shart on here, I am NOT responsible for anything illegal you do or anything related to it.
- This platform isn’t ready for Enterprise use yet, use it at your own risk if you’re using it for Enterprise purposes.
- **AI WAS USED FOR DEBUGGING AND THE .yml GITHUB ACTIONS FILES**

## How to join servers
- To make a server, run the `server.py` (duh).
**Cloudflare Method**
**Windows**
`winget install --id Cloudflare.cloudflared`
Start the Chatty server
`python3 server.py --public`
The public tag handles everything else for you!


**macOS (Homebrew)**
`brew install cloudflared`
Start the Chatty server
`python3 server.py --public`
The public tag handles everything else for you!


**Linux (Debian based / Ubuntu)**
`curl -L --output cloudflared.deb https://github.com/cloudflare/cloudflared`
`sudo dpkg -i cloudflared.deb`
Start the Chatty server
`python3 server.py --public`
The publix tag handles everything else for you!


Now your friends don't need to do a bunch of stuff to join you! **Keep in mind that the server address resests every session, eg. you restart `server.py`.

## List of commands

- `/theme cooltheme67` change your theme based on ze list (run the command to see the list of themes)
- `/dm @user mesagemessagemessage` send a private message to whoever you want 
- `/password-change-skibidi67 coolpassword1234` change yo password
- `/join` join rooms / create rooms if no exist
- `/invite` generates a very long invite code so other pple can join!

# Run tags
- `python3 server.py --public` run your server with cloudflared public URL (you users can put in the URL in the server join firld when logging in)

## Contributing
It would be very helpful for me if you could contribute in anyway you can, like opening pull reauest, making issues, or even improving documentation!

## Cool pics

![alt text](<Screenshot 2026-12-13 203550.png>)

![alt text](<Screenshot 2026-12-13 085805.png>)

