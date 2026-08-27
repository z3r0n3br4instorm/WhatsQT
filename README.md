# WhatsQT

A native, ultra-lightweight **Qt6** desktop client for WhatsApp.

![WhatsQT Screenshot](assets/image.png)

- **No Electron / No WebEngine**: 100% native Qt widgets with near-zero CPU and memory footprint.
- **37 Themes**: Desktop skins (Natura, GTK 2/3, Windows, system Qt palette), editor palettes (Catppuccin, Tokyo Night, Gruvbox, Rosé Pine, Nord, Dracula, Ayu, One, Solarized, Everforest and more), plus cyberpunk skins that reshape the widgets themselves - hexagonal avatars, neon outlines and monospace HUD lettering.
- **Voice Notes & Audio**: Inline audio player with play/pause and progress seekbar, plus direct voice note recording.
- **Stickers & Emojis**: Browse, search, star favorites, and send synced WhatsApp stickers and emojis.
- **Clipboard Image Paste**: Direct `Ctrl+V` pasting of screenshots and images with caption previews.
- **Message Forwarding & Quoted Replies**: Right-click or double-click to reply or forward messages.
- **Auto Reply Mode**: Answers chosen contacts and groups automatically, in your own texting style, using Google Antigravity (`agy`) + Gemini 3.5 Flash.
- **QR & 8-Digit Phone Pairing**: Link instantly with QR code or phone number.
- **Flexible Backend**: Run the server locally via Docker or host remotely on a VPS.

---

## Quick Start (Installer)

Run the installer to set up Docker, dependencies, and add WhatsQT to your Application Menu and Runners (LXDE, XFCE, Openbox, Rofi, dmenu):

```bash
chmod +x install.sh
./install.sh
```

---

## How to Launch

Once installed, you can launch WhatsQT anytime by:
- **Runner (LXDE / XFCE / Openbox)**: Press `Alt + F2` and type `whatsqt`
- **Application Menu**: Open **Internet** / **Chat** -> **WhatsQT**
- **Terminal**: Type `whatsqt` or run `./run-client.sh`

---

## How to Link WhatsApp

1. Launch WhatsQT.
2. Open WhatsApp on your phone:
   - Go to **Settings** or **Menu** -> **Linked Devices** -> **Link a Device**.
   - Scan the QR code displayed on screen.
3. *Alternative (No camera)*: Click the **Link with Phone Number** tab and enter your phone number to receive an 8-digit pairing code.

---

## Shortcuts & Usage

| Action | Shortcut / Method |
|---|---|
| **Send Message** | `Enter` |
| **New Line** | `Shift + Enter` |
| **Paste Image from Clipboard** | `Ctrl + V` in chat input |
| **Pick Stickers / Star Sticker** | Click Sticker icon / Right-click sticker |
| **Pick Emojis** | Click Emoji icon |
| **Attach Files & Photos** | Click Paperclip icon |
| **Refresh Chat List** | `F5` |
| **Sync Profile Pictures** | Menu: **Chats** -> **Sync Contact Pictures** |
| **Settings (Host / Token)** | `Ctrl + S` |
| **Auto Reply Mode** | `Ctrl + R` |
| **Quit** | `Ctrl + Q` |

---

## Auto Reply Mode

Auto Reply Mode answers incoming messages for you, written in your own voice. Drafting
happens locally through the **`agy`** CLI (Google Antigravity) using **Gemini 3.5 Flash**
by default, then WhatsQT sends the message from your account.

**Requirements**: the `agy` binary installed and signed in on this machine, plus a plain
`.txt` file containing some of your own WhatsApp chat history (a standard WhatsApp chat
export works well).

### Setup

1. Open **Tools -> Auto Reply Mode...** (`Ctrl + R`).
2. **Style tab**: pick your chat-history `.txt`, then press **Analyse & Learn Style**.
   WhatsQT runs `agy` over the history, distils your texting voice, and converts the file
   into a real agy SKILL at:
   ```
   ~/.local/share/WhatsQT/agy_workspace/.agents/skills/whatsqt-chat-style/
       SKILL.md                      # generated instructions
       references/chat-history.txt   # your supplied history
       references/style-profile.md   # voice profile distilled by agy
   ```
   Use **Dry run** on the same tab to preview a reply without sending anything.
3. **Who tab**: choose the scope - only ticked chats, every contact, every group, or
   everything.
4. **Engine tab**: model, cooldown, hourly cap, context depth, maximum reply length, and
   whether groups only trigger on an `@` mention.
5. Tick **Enable Auto Reply Mode** and save. The status bar shows the live state; the
   **Activity tab** logs every draft, send, skip and error.

### Behaviour & safety rails

- Never replies to your own messages, status updates or broadcasts.
- Groups only trigger when you are mentioned (configurable), and replies quote the message
  they answer.
- Per-chat cooldown (default 45s) and hourly cap (default 12) stop reply loops.
- Media messages are ignored by default.
- The agent stays silent instead of replying to scams, OTP/credential requests, medical or
  legal questions and emergencies; when it does not know a fact it answers non-committally
  rather than inventing one.
- Standing instructions (e.g. *"I am travelling until Friday"*) can be added on the Style tab.

Regenerate the SKILL whenever you update the `.txt` - the dialog flags a stale SKILL.

---

## Server Management

The backend container runs automatically in Docker. If you ever need to manage it manually:

- **Start backend**: `docker compose up -d`
- **Stop backend**: `docker compose down`
- **Restart backend**: `docker compose restart`
- **View server logs**: `docker compose logs -f`

---

## Network Access & Remote Hosting

**By default the backend is private.** It is reachable only from the machine it runs on and
is not exposed to your LAN or the internet:

- **Docker**: published on the host loopback -> `ports: "127.0.0.1:3000:3000"` in `docker-compose.yml`
- **Bare metal**: `run-server.sh` binds `HOST=127.0.0.1`

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `3000` | Port the server listens on |
| `HOST` | `127.0.0.1` (`0.0.0.0` inside the container) | Bind address of the Node process |
| `AUTH_TOKEN` | *(empty)* | Shared secret required on every API/WebSocket request |

### Hosting the backend somewhere else

To reach the server from another machine (a VPS, or your phone/laptop on the same LAN),
**set a token first**, then open up the binding:

**With Docker** - edit `docker-compose.yml`:

```yaml
ports:
  - "0.0.0.0:3000:3000"     # was 127.0.0.1:3000:3000
environment:
  - PORT=3000
  - HOST=0.0.0.0            # leave this alone, see note below
  - AUTH_TOKEN=your-long-random-secret
```

Then `docker compose up -d` to re-create the container (a plain `restart` keeps the old
port binding).

> **Note on `HOST` in Docker**: `HOST` is the bind address *inside* the container and must
> stay `0.0.0.0` - Docker's port forwarding cannot reach a process bound to the container's
> own loopback, so setting it to `127.0.0.1` makes the server unreachable even from your own
> machine. External exposure is controlled entirely by the `ports:` mapping.

**Without Docker** - pass the variables to `run-server.sh`:

```bash
HOST=0.0.0.0 PORT=3000 AUTH_TOKEN=your-long-random-secret ./run-server.sh
```

### Pointing the client at it

In WhatsQT open **Settings** (`Ctrl + S`) and set:

- **Server Host URL / IP**: `http://<server-ip-or-domain>:3000`
- **Auth Token**: the same `AUTH_TOKEN` you set on the server

Use **Test Connection** to confirm before saving.

> **Security**: this server drives a live WhatsApp account - anyone who can reach it can read
> and send your messages. Never expose it without `AUTH_TOKEN`, and prefer a VPN (WireGuard,
> Tailscale) or an SSH tunnel (`ssh -L 3000:127.0.0.1:3000 user@vps`) over a public port. Note
> that Docker publishes ports via its own iptables rules, which bypass UFW - a host firewall
> denying port 3000 will *not* protect a `0.0.0.0` mapping. Verify the binding with
> `ss -tlnp | grep 3000`.

---

## Project Structure

```
WhatsQT/
├── client/              # Native Qt6 Desktop Application (Python / PyQt6)
│   ├── main.py          # Application entry point
│   ├── main_window.py   # Main window & layout
│   ├── theme.py         # Theme engine: 37 palettes + component style variants
│   ├── icons.py         # SVG vector icons
│   ├── thread_utils.py  # Thread lifecycle manager
│   ├── utils.py         # Shared helpers
│   ├── auto_reply.py    # Auto Reply Mode: agy runner, SKILL builder, engine
│   └── widgets/         # Chat view, bubbles, stickers, emojis, QR, auto reply
├── server/              # WhatsApp Web Bridge (Node.js / whatsapp-web.js)
│   └── server.js        # REST API & WebSocket event server
├── docker-compose.yml   # Server container definition
├── install.sh           # 1-command installer & desktop integrator
├── run-client.sh        # Client launcher script
└── run-server.sh        # Local server script
```
