# Release Notes - v1.0.0

## Summary
Initial release of Archy 2 with a modular plug-and-play engine for plugins, prefix commands, and slash commands.

## Features
- **Core Engine & Logging:** Dynamic loading for `plugins/`, `commands/`, and `slash_commands/` with rotating file logs (`logs/archy.log`).
- **Triggers & Help:** Supports custom per-server prefixes (`/prefix`, `!prefix`), `archy <command>`, `@Bot` mentions, and role-aware help (admin commands delivered to admin DMs; normal users see standard commands).
- **Economy (`eco/`):** Unified ArchCoins (`AC`) SQLite ledger (`BEGIN IMMEDIATE` transactions, `CHECK >= 0` constraints, persistent cooldowns, audit log) with `balance`, `daily`, `work`, `pay`, `deposit`, `withdraw`, `rich`, and `ecoadmin`/`eco_admin`.
- **Profiles (`profile/`):** `/start` and `!start` initialize user profiles, permanently preserving `original_name` while allowing custom nicknames, bios, fonts, and backgrounds.
- **Shop (`shop/`):** Interactive button and arrow-key shop UI (`<`, `>`, `All`, `Fonts`, `Backgrounds`, `Secrets`, `Buy`, `Equip`) for profile card fonts, backgrounds, and secret items.
- **Rank (`rank/`):** XP tracking and `rank`, `weekly`, `monthly`, and `yearly` leaderboards with channel filtering and start/stop controls.
- **Grabber (`grabber/`):** Random active-chat ArchCoins drops claimed via `grab <code>` with admin start/stop/toggle controls.
- **Quizzes (`quiz/`):** Admin quiz creation (`quiz create`) with automatic `300-500 AC` rewards and single-attempt protection.
- **Preferences:** Per-command `mute`, `unmute`, and selective `dm` routing.
