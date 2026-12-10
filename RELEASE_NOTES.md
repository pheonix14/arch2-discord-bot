# Release Notes - Base 1 (v1.0.0)

## Overview
Base 1 release of **Arch2 Discord Bot** (`Archy 2`), built on a modular plug-and-play engine with full SQLite persistence and live `watchdog` hot-reloading.

## Highlights
- **Plug-and-Play Runtime:** Auto-discovers `plugins/`, `commands/`, and `slash_commands/`, with `watchdog` hot-reloading and automatic crash recovery (`main.py`).
- **Terminal Launcher & Color Logger:** `archy2` CLI command with color-coded console logs (red for failures/not found, blue for active processes, green for completed actions) and plain rotating logs (`logs/archy.log`).
- **Flexible Triggers & Red Paginated Help:** Supports custom per-server prefixes (`prefix`), `archy <command>`, `@Bot` mentions, case-insensitive commands, closest-match command suggestions with 19s auto-delete, and a red paginated help embed (`<` and `>` page buttons) with admin commands sent to admin DMs.
- **Economy (`eco/` - ArchCoins / AC):** Atomic SQLite ledger (`BEGIN IMMEDIATE`, `CHECK >= 0`, persistent cooldowns, audit log) with `balance`, `daily`, `work`, `flip` (200-600 AC, 30s shared minigame cooldown), `pay`, `deposit`, `withdraw`, `rich`, and `ecoadmin`/`eco_admin`.
- **Profiles & PNG Cards (`profile/`):** Auto-created on `start` or `grab`, preserving `original_name` across nickname/bio edits, rendering `800x280` PNG profile cards (`profile`, `pc`) with avatar, level, AC, custom sticker collage background, and `pc coin hide`.
- **Shop (`shop/`):** Interactive button and arrow-key shop UI (`<`, `>`, `All`, `Fonts`, `Backgrounds`, `Secrets`, `Buy`, `Equip`) with live PNG product demo previews for profile fonts, backgrounds, and 3 unique secret items (`secret_1`, `secret_2`, `secret_3` at 777 AC, limit 1 per user).
- **Rank (`rank/`):** XP tracking and `rank`, `weekly`, `monthly`, and `yearly` leaderboards with channel filtering and start/stop controls.
- **Grabber (`grabber/`) & Quizzes (`quiz/`):** Random active-chat AC drops (`grab <code>`) and admin-created quizzes (`300-500 AC` rewards, single-attempt enforcement).
- **Data Export & Sync (`storage/`):** Admin `export` command supporting `.csv`, `.json`, and Supabase PostgREST sync.
