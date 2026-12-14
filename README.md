# Archy 2

Modular Discord bot built on a plug-and-play plugin, prefix command, and slash command engine.

## Structure

- `main.py` - Entry point
- `engine.py` - Bot lifecycle, event wiring, and module loading
- `plugin.py` - Plugin discovery and execution (`plugins/`)
- `command.py` - Prefix command loader (`commands/`) and per-command mute/unmute/DM preferences
- `slash.py` - Slash command loader and tree sync (`slash_commands/`)
- `helper.py` - Embed builders, prefix resolution, and shared utilities
- `logger.py` - Console and rotating file logging (`logs/archy.log`)
- `eco/` - Atomic SQLite ArchCoins (`AC`) ledger with audit logging
- `rank/` - Weekly, monthly, yearly, and all-time XP tracking
- `grabber/` - Random active-chat ArchCoins drops
- `quiz/` - Server quizzes with automated `300-500 AC` rewards
- `shop/` - Interactive button-driven shop for profile card fonts, backgrounds, tools (`Wireshark` & `!wireshark`, `!tools`), and revealed secrets (`John the Ripper` & `!rip @user`)
- `profile/` - Persistent user profiles preserving original usernames across nickname changes
- `chess/` - SQLite-persisted DM & Solo AI chess (`data/chess.db`), selectable match timers, material tiebreakers, live channel board updates, and `!games list` directory
- `pogo_link/` - Real-time PogoBot reward mediator (`!pogo`, `!pogoidset <id>`, `!pogo_admin`) linking Pogo Member IDs to Discord accounts

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Add your DISCORD_BOT_TOKEN to .env
.venv/bin/python main.py
```

## Triggers

Commands can be invoked with:
- Custom server prefix (default `!`, configurable with `prefix`)
- `archy <command>`
- Bot mention (`@Archy <command>`)
- Slash commands (`/help`, `/start`, `/profile`, `/shop`, etc.)

## Storage & Optional Supabase
- `SUPABASE_URL` and `SUPABASE_KEY` are **optional**.
- If no Supabase credentials are provided, the bot automatically uses **local JSON storage** (`storage/`) for all data (chess ranks, game filters, etc.).

## Bot Invite Link & Required Permissions
Use this OAuth2 URL template (replace `<YOUR_CLIENT_ID>` with your Application ID from the Discord Developer Portal, or run `/invite` / `!invite`):
```text
https://discord.com/oauth2/authorize?client_id=<YOUR_CLIENT_ID>&scope=bot+applications.commands&permissions=274878295104
```
- **Scopes**: `bot`, `applications.commands`
- **Permissions (`274878295104`)**: View Channels, Send Messages, Send Messages in Threads, Manage Messages, Embed Links, Attach Files, Read Message History, Add Reactions, Use External Emojis.
- **Privileged Gateway Intent**: Enable **Message Content Intent** under **Bot** settings for `@Archy` and prefix commands.
