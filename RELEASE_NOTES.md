# Release Notes — V2.56.3

## What's New in V2.56.3
- **Chess Fixes, Persistence, Time Limits & Channel Updates**:
  - Fixed DM typed move/resign bug (`plugins/chess_plugin.py`), checkmate/stalemate/end-game finalization, and Solo AI draw/leaderboard guards; added **Claim Draw** (threefold repetition & 50-move rule) and stale DM button cleanup.
  - Added SQLite game & timer persistence (`data/chess.db`) with `DynamicItem` buttons so active matches survive restarts and hot-reloads.
  - Added selectable **shared match time limits** (`3m`, `5m`, `10m`, `15m`, `30m`, `none`, or custom `1–180m`); when time expires, remaining piece material value (`P=1, N=3, B=3, R=5, Q=9`) decides the winner or a tie draw.
  - Added **live PvP channel updates**: every move posts a fresh update message with the rendered `board.png` and move narration in the challenge channel.
- **PogoBot Setup Guide & ID Mediator (`!pogo` & `!pogoidset`)**:
  - Upgraded `!pogo` / `/pogo_admin setup` to provide a real-time setup guide for members and an interactive admin setup view (`enabled`, `announce`, `reward`, `pogo_bot_id`, `#channel`, auto-detect).
  - Added `!pogoidset <pogo_id>` / `/pogoidset` so users link Pogo Member IDs (e.g. `BCL-AOT-0154`, `BCL-ADTU-0009`) to their Discord UID.
  - Mediated PogoBot congratulations across replied-to messages, embeds, Pogo Member IDs, and learned Pogo names without mis-crediting third-party posters when an unlinked ID is present.
- **Shop Secrets, Tools (`!tools`), John the Ripper (`800 AC`) & Wireshark (`1300 AC`)**:
  - Revealed `secret_1` of 3 shop secrets as **John the Ripper** (`800 AC`, `assets/john_the_ripper.png`) and added dedicated `shop/john_the_ripper.py`, `!rip @username`, and `/rip @username` (**5%–10%** wallet AC steal at **40%** success, `300s` cooldown).
  - Added **Wireshark** (`1300 AC`, `assets/wireshark.png`) in the new Shop **Tools** tab (`shop tools`), with `shop/wireshark.py`, `!wireshark`, and `/wireshark` to scan up to **10** recently active users with **> 0 AC** (Wallet + Total AC, `60m` cooldown).
  - Added `!tools` / `/tools` directory listing both **John the Ripper** & **Wireshark**, categorized under **Tools** in `!help`.
- **Fun & Games Directory (`!games list` / `/games list`)**:
  - Upgraded `!games` / `!games list` and `/games list` to display a complete directory of playable fun & games commands (`flip`, `grab`, `chess`, `cb`, `quiz`, `work`, `daily`, `shop`, `tools`, `rip`, `wireshark`) alongside channel filter settings.
- **Reaction Quizzes, `!quizbutton` & `@archy` Role Mentions**:
  - Added emoji-reaction quizzes with configurable winner limits and `!quizbutton` / `/quizbutton` admin quiz controls (`quiz/`, `commands/quiz/quizbutton.py`, `slash_commands/quiz/quizbutton.py`).
  - Added managed `@archy` role-mention prefix recognition (`<@&role_id> `) alongside user `@Archy`, `archy `, and custom guild prefixes (`helper.py`).

## Previous V2.4 Highlights
- **Shortcut Command `cb @user`**:
  - Added `/cb @user` and `@Archy cb @user` (`!cb @user`) as a quick shortcut to challenge someone to real-time DM chess.
- **Direct DM `chess resign` & `resign`**:
  - Typing `chess resign` or `resign` directly in DM (without any prefix) now resigns the active game cleanly, alongside `/chess resign` and `@Archy chess resign`.
- **Updated Invite & Permissions Link**:
  - Updated `/invite` / `!invite` (`helper.py`) and `README.md` with permissions bitmask `274878295104` (`View Channels`, `Send Messages`, `Send Messages in Threads`, `Manage Messages`, `Embed Links`, `Attach Files`, `Read Message History`, `Add Reactions`, `Use External Emojis`).

## Previous V2.x Highlights
- Interactive 2-step Piece & Destination Buttons + board move highlights in DM chess.
- Address-based moves (`e2 e4`, `c3` then `c4`), Solo AI (`easy`/`medium`/`hard`), and Weekly Chess Ranks (`/chess rank`).
- Games Channel Filter (`/games filter`, `/games unfilter`, `/games list`) and universal pagination (`nt` / `pr`).
