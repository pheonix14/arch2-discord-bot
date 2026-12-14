# Chess, PogoBot Mediator & Shop Secret #1 (V2.5) Design

Date: 2026-12-14. Status: Approved by the user on 2026-12-14.

## Intent
Ship **V2.5** of `arch2-discord-bot` covering three tracks:
1. **Chess fixes, persistence, timer & channel updates:** Fix broken DM typing/resign and incomplete end-game handling, persist active chess games and match timers in SQLite (`data/chess.db`) so games survive bot restarts/hot-reloads, add a selectable total match timer that decides a winner by remaining board material when time runs out, and post per-move board updates to the guild channel where the challenge was accepted.
2. **PogoBot congratulation setupper & ID mediator:** Make `!pogo` provide a real-time setup guide and easy interactive admin setup UI, and add `pogoidset <id>` so Archy maps Pogo Member IDs (e.g., `BCL-AOT-0154`, `BCL-ADTU-0009`) to Discord UIDs and mediates PogoBot congratulation rewards.
3. **Shop Secrets & John the Ripper (`secret_1`):** Keep 3 shop secrets, reveal `secret_1` as **John the Ripper** priced at **800 AC** using the user-supplied icon (`assets/john_the_ripper.png`), and add a dedicated module (`shop/john_the_ripper.py`) + `rip @username` command allowing owners to steal 5–10% of another member's wallet ArchCoins at a 40% success rate.

## Goals, Non-Goals, Anti-Goals
- **Goals:**
  - Every move entry path (DM buttons, typed DM moves/commands, slash `/chess move`, prefix `!chess move`) reliably detects and finalizes checkmate, stalemate, insufficient material, draw claims, resignation, and timer expiry.
  - Active chess games (FEN, move history, players, channel ID, time limit & `ends_at`, draw offer, pending selection) persist in SQLite (`data/chess.db`), and DM buttons use `discord.ui.DynamicItem` so active games and timers survive restarts and hot-reloads.
  - Players can select a shared match time limit; on expiry, winner is decided by remaining piece material score (`P=1, N=3, B=3, R=5, Q=9`) or draw if tied.
  - Accepted PvP challenges post a fresh channel message with `board.png` and move narration (`<@player> (Color) played ...`) on every DM move and end-game event.
  - `!pogo` gives members a clear guide + `!pogoidset <id>` flow and gives admins an interactive real-time setup panel (enable/disable, announcements on/off, reward AC, PogoBot ID / auto-detect, announcement channel, user link overrides).
  - Shop lists 3 secrets (`John the Ripper` at 800 AC, `Secret Two` at 777 AC, `Secret Three` at 777 AC); `ShopView` renders `assets/john_the_ripper.png` on `secret_1`'s preview card; owners can run `!rip @user` (and `/rip @user`) to attempt a 5–10% steal at 40% success rate.
  - Automated unit/integration tests (`pytest`) pass before creating git tag & GitHub release `v2.5`.
- **Non-Goals:**
  - Adding per-player Fischer/increment chess clocks (user selected shared total match timer with material tiebreak).
  - Replaying historical finished chess games from SQLite.
  - Revealing `secret_2` or `secret_3` in this release.
- **Anti-Goals:**
  - Breaking existing `chess_weekly_ranks.json` schema, existing `pogo_settings` / `pogo_rewards` SQLite rows, `shop_items` / `user_inventory` foreign keys, or `CommandManager`/`SlashManager`/`PluginManager` loading contracts.
  - Posting `<@0>` mentions or AI records into weekly PvP chess ranks.

## Constraints
- **Runtime:** Python `3.13.14` (`C:\Users\Roset\AppData\Local\Programs\Python\Python313\python.exe`), `discord.py==2.7.1`, `chess==2.0.0` (`python-chess`, GPL-3.0-or-later), `pillow>=10.0.0`, `watchdog>=4.0.0`, SQLite3.
- **Intents:** `Engine` enables `discord.Intents.default()` + `intents.message_content = True` (`intents.members` is `False`), so uncached member lookup cannot rely solely on `guild.members`.
- **Discord UI limits:** A `discord.ui.View` allows at most 5 rows (`0..4`), max 5 items per row, max 25 components total, `custom_id` max length 100 chars (`DynamicItem`), and 3-second interaction acknowledgment deadline.
- **Channel filters:** Existing `chess.games_filter.is_channel_allowed` must continue gating guild chess commands.

## Approach
- **Chess: Approach C** — Dedicated `ChessStore` (`data/chess.db`), `discord.ui.DynamicItem` persistent DM controls, `asyncio` match timer + startup recovery, and per-move `guild_channel_id` broadcasts.
- **Pogo: Option A** — `pogo_user_links` (`pogoidset`) mediator table, per-guild `announce` & `announce_channel_id`, and `PogoSetupView` interactive guide/controls.
- **Shop Secret #1: Option A** — Update `secret_1` in `shop/store.py` (`name="John the Ripper"`, `price=800`), store uploaded image at `assets/john_the_ripper.png`, render it in `shop/preview.py`, implement steal mechanics in dedicated `shop/john_the_ripper.py` wired into `shop/secrets.py`, and expose `!rip` + `/rip`.

---

## Design & Architecture

### Track 1: Chess (`chess/`, `plugins/chess_plugin.py`, `commands/chess/`, `slash_commands/chess/`, `reloader.py`, `config/settings.json`, `requirements.txt`)
1. **SQLite Game Persistence & Restart Recovery (`chess/store.py` + `chess/service.py`):**
   - `config/settings.json`: add `"chess_db_path": "data/chess.db"`.
   - New `ChessStore` (`chess/store.py`) backed by `data/chess.db` (`timeout=10.0`, modelled on `grabber/store.py` / `pogo_link/store.py`):
     ```sql
     CREATE TABLE IF NOT EXISTS chess_games (
         game_id TEXT PRIMARY KEY,
         white_id INTEGER NOT NULL,
         black_id INTEGER NOT NULL,
         fen TEXT NOT NULL,
         moves_json TEXT NOT NULL,
         guild_channel_id INTEGER,
         draw_offer_by INTEGER,
         is_ai INTEGER NOT NULL DEFAULT 0,
         ai_difficulty TEXT NOT NULL DEFAULT 'medium',
         time_limit_seconds INTEGER,
         started_at REAL,
         ends_at REAL,
         pending_from_json TEXT NOT NULL DEFAULT '{}',
         last_dm_messages_json TEXT NOT NULL DEFAULT '{}',
         finished INTEGER NOT NULL DEFAULT 0,
         updated_at REAL NOT NULL
     );
     ```
   - `ChessManager` attaches `ChessStore` lazily and holds `active_games: dict[int, ChessGame]` + `games_by_id: dict[str, ChessGame]`.
   - `game_id` uniqueness: generate compact unique IDs (e.g. 12-char hex token `uuid.uuid4().hex[:12]`) so `DynamicItem` `custom_id`s stay well under Discord's 100-char limit and players can rematch freely.
   - Persist state transitions (`create_game`, `create_solo_game`, `process_dm_move`, `pending_from` update, `draw_offer_by` update, `last_dm_messages` update, `end_game`) immediately to `chess_games` (on `end_game`, mark `finished = 1`).
   - **Idempotent Startup / Plugin Attach Recovery (`restore_active_games(bot)`):**
     - Guard against duplicate scheduling on gateway reconnects using `manager._restored` flag (and deduplicating active `timer_task` per `game_id`).
     - Loads all rows with `finished = 0`, reconstructs `ChessGame` (`pychess.Board(row["fen"])`, `json.loads(moves_json)`, etc.), and registers them into `manager.active_games` and `manager.games_by_id`.
     - If `ends_at is not None`: if `ends_at <= time.time()`, immediately resolve timeout (`resolve_timeout(bot, game)`); otherwise schedule `_watch_match_timer(bot, game)` for `ends_at - time.time()`.
   - **Persistent DM Controls (`discord.ui.DynamicItem`):**
     - Register dynamic button classes via `bot.add_dynamic_items(...)` in `ChessPlugin.run` (and remove in `on_unload`):
       - `ChessPieceButton` (`custom_id = f"cp:{game_id}:{sq}"`)
       - `ChessDestButton` (`custom_id = f"cd:{game_id}:{uci}"`)
       - `ChessActionButton` (`custom_id = f"ca:{game_id}:{action}:{param}"`, where `action` is `more`, `back`, `board`, `draw_offer`, `claim_draw`, `resign`)
       - `ChessDrawReplyButton` (`custom_id = f"cdr:{game_id}:{offerer_id}:{accept|decline}"`)
     - Note: `DMGameView` itself uses `timeout=None` with `DynamicItem` instances so pre-restart and post-restart DM buttons both dispatch cleanly through `ChessManager` / `ChessStore`.
     - Store `last_dm_message_ids: dict[int, tuple[int, int]]` (`user_id -> (channel_id, message_id)`) in SQLite so when a newer board is sent or the game ends, the previous DM message's buttons are safely stripped (`edit(view=None)`).

2. **End-Game & Checkmate Fixes:**
   - `plugins/chess_plugin.py`: Pass `(bot, message)` to `is_command_message(bot, message)`. Recognize `resign` / `chess resign`, `board` / `chess board`, and `claim draw` / `draw` (when `board.can_claim_draw()` is True).
   - `chess/service.py`:
     - Centralize `async def resign_game(bot, game, user_id)` and `async def finalize_game(bot, game, *, winner_id=None, is_draw=False, status_note="")` guarded by per-game `asyncio.Lock` (`game._lock`) so simultaneous moves, resigns, and timer expirations cannot double-end or double-record a match.
     - `_outcome_text(game)`: handle `game.is_ai` (`"Archy AI"` when `black_id == 0` wins) and explicitly format checkmate, stalemate, insufficient material, 75-move, 5-fold, 50-move claim, and threefold repetition claim.
     - Weekly ranks: record `record_chess_result` only for PvP (`not game.is_ai`), keeping Solo AI (`id=0`) out of `chess_weekly_ranks.json`.
     - Draw claims: add **"Claim Draw"** button (`ChessActionButton` on row 4) whenever `game.board.can_claim_draw()` is True (max 5 buttons on row 4 even when `Back` is shown; total components <= 25).
     - `offer_draw`: reject cleanly in Solo AI (`"You cannot offer a draw to Archy AI."`) instead of calling `bot.fetch_user(0)`.
     - Channel & DM resilience: `_resolve_channel(bot, channel_id)` tries `bot.get_channel` then `await bot.fetch_channel`; `send_board_to_player` catches `discord.HTTPException` so a failed DM to one user never aborts notifying the opponent or guild channel.
   - `reloader.py`: Include `"chess"` in `_classify_path`, `watch_dirs`, and `purge_feature_modules()`.
   - `requirements.txt`: Add `chess>=2.0.0`.

3. **Selectable Total Match Time Limit & Material Tiebreak:**
   - **Helper `parse_time_limit(raw: Optional[str]) -> Optional[int]`:** Accepts `none`/`unlimited`/`0` -> `None`; presets `3m`/`5m`/`10m`/`15m`/`30m` or `<N>m` (`1..180` minutes) -> `N * 60` seconds. Reject invalid tokens with clear usage error.
   - **Selection points:**
     - `ChallengeView` (`challenger_id`, `opponent_id`, `guild_channel_id`, `time_limit_seconds`): row 0 has **Accept** / **Decline**; row 1 has a `discord.ui.Select` ("Match Time Limit: No Limit / 3 min / 5 min / 10 min / 15 min / 30 min") usable by challenger or opponent before Accept (updates the challenge embed in-place).
     - Commands: `/chess challenge @opponent [time_limit]`, `/cb @opponent [time_limit]`, `/chess solo [difficulty] [time_limit]`, `!chess challenge @user [time]`, `!cb @user [time]`, `!chess solo [difficulty] [time]`. (If `!chess solo 5m` omits difficulty and passes a time token, treat difficulty as `medium` and time as `5m`.)
   - **Countdown & Expiry:**
     - Starting a timed game sets `started_at = time.time()`, `ends_at = started_at + time_limit_seconds`, saves to SQLite, and spawns `asyncio.create_task(_watch_match_timer(bot, game))` sleeping until `ends_at` (guarded by `asyncio.CancelledError` and `game._lock`).
     - DM embeds and channel embeds show `Time Left: <t:{int(ends_at)}:R>` (`discord.utils.format_dt`).
     - `calculate_material_score(board) -> tuple[int, int]` sums `PAWN=1, KNIGHT=3, BISHOP=3, ROOK=5, QUEEN=9` for White and Black.
     - On expiry under `game._lock`: if `not game.finished`, higher material wins (`Time's up! <@winner> wins on material (X vs Y pts)!`, naming `"Archy AI"` if Solo AI wins); equal material is a draw (`Time's up! Equal material (X vs Y pts) — Draw!`). Calls `finalize_game` -> sends final board + result to both DMs and the guild channel.
     - `ChessManager.end_game` cancels `game.timer_task` and marks the row finished in SQLite.

4. **Channel Move-by-Move Updates (`guild_channel_id`):**
   - On every PvP move (`not game.is_ai` and `game.guild_channel_id` set):
     - Post a fresh message to `_resolve_channel(bot, game.guild_channel_id)` containing a fresh `board.png` (White's perspective, last-move and check highlights) and an embed:
       - Title: `"Chess Match Update"` (or `"Chess Match Finished"` if `game.finished`).
       - Narration line: `<@{mover_id}> ({color}) played \`{san}\` (\`{from_sq} -> {to_sq}\`)` with capture/check/checkmate indicator, current turn (`Next: <@{next_id}> ({next_color})`) or game-over result, recent moves (last 10), and remaining timer `<t:{int(ends_at)}:R>` if timed.
   - Also post fresh channel messages with `board.png` on resignation, mutual/claimed draw, and timer expiry when `guild_channel_id` is set.
   - For Solo AI started in a guild channel, post only match start and match finished summaries to the guild channel (moves remain in DM).

---

### Track 2: PogoBot Setup Guide & ID Mediator (`pogo_link/`, `plugins/pogo_plugin.py`, `commands/pogo/`, `slash_commands/pogo/`)
1. **SQLite Schema Extensions (`pogo_link/store.py`):**
   - `pogo_settings`: add columns via idempotent `PRAGMA table_info` migration:
     - `announce INTEGER NOT NULL DEFAULT 1`
     - `announce_channel_id INTEGER` (nullable; `NULL` = reply in message channel)
   - `pogo_user_links` table:
     ```sql
     CREATE TABLE IF NOT EXISTS pogo_user_links (
         guild_id INTEGER NOT NULL,
         user_id INTEGER NOT NULL,
         pogo_id TEXT NOT NULL,
         pogo_name TEXT,
         updated_at REAL NOT NULL,
         PRIMARY KEY (guild_id, user_id),
         UNIQUE (guild_id, pogo_id)
     );
     ```
   - Methods: `set_user_pogo_id(guild_id, user_id, pogo_id, pogo_name=None)` (normalizes `pogo_id` to `strip().upper()`, rejects if already owned by another user in the guild), `clear_user_pogo_id(guild_id, user_id)`, `admin_unlink_pogo_id(guild_id, pogo_id_or_user_id)`, `get_user_link(guild_id, user_id)`, `get_link_by_pogo_id(guild_id, pogo_id)`, `get_link_by_pogo_name(guild_id, pogo_name)`, `list_user_links(guild_id)`, `update_pogo_name(guild_id, user_id, pogo_name)`.
2. **`pogoidset` Command (Prefix & Slash):**
   - `commands/pogo/pogoidset.py` (`name="pogoidset"`, `aliases=["setpogoid", "pogoid"]`, `hidden=False`, `admin_only=False`):
     - No args: show current linked Pogo ID (or prompt with example `!pogoidset BCL-AOT-0154`).
     - `clear` / `unlink`: unlink caller's Pogo ID.
     - `<pogo_id> [optional pogo name...]`: link caller's Discord UID to normalized `pogo_id` (2–64 chars, no whitespace in `pogo_id`; if extra tokens given, store as optional `pogo_name`).
   - `slash_commands/pogo/pogoidset.py` (`/pogoidset [pogo_id] [pogo_name] [clear]`): matching slash command.
3. **Mediator Parsing & Resolution (`pogo_link/watcher.py`, `plugins/pogo_plugin.py`):**
   - Extract text across `message.content` + `message.embeds` (title, description, fields) for both PogoBot's message and any referenced message.
   - Match `Great going, <parsed_name>! That's project #<num>`.
   - Extract candidate Pogo IDs from text (`Member : <ID>`, `ID : <ID>`, `BCL-[A-Z0-9-]+`, and case-insensitive token scan against all registered `pogo_id`s in the guild so any format like `BCL-AOT-0154` anywhere in the message is matched).
   - **Target resolution order:**
     1. Registered `pogo_id` found in referenced message or PogoBot's message -> lookup in `pogo_user_links` (`get_link_by_pogo_id`). Update `pogo_name` on that link to `parsed_name` if not yet set or changed.
     2. `parsed_name` matched uniquely against `pogo_user_links` (`get_link_by_pogo_id` or `get_link_by_pogo_name`).
     3. Non-bot Discord `@mention` in PogoBot's message.
     4. If an **unregistered explicit Pogo ID** (`BCL-[A-Z0-9-]+` or `Member : <ID>`) appears in the referenced/bot message, do **not** guess `ref_msg.author` (prevents mis-crediting mentors/proxies); instead, if guild `announce` is enabled, post a concise reminder prompting the user to link via `!pogoidset <ID>` without marking `message_id` rewarded yet. If **no** Pogo ID token appears (e.g., `Srijan Das`), fall back to non-bot `ref_msg.author`. *(Agent's call — reversible.)*
     5. Guild member `name`/`display_name`/`global_name` match (plus `guild.query_members(query=parsed_name, limit=5)` wrapped safely in `try/except` when not cached).
   - **Announcement:** Check `settings["announce"]` per guild (using `settings["announce_channel_id"]` if accessible, else falling back to `message.channel`). Send a clean congratulations + AC reward embed mentioning `<@target_user.id>` and showing Pogo ID (if linked), Project `#N`, `+Reward AC`, and `New Balance`.
4. **Real-Time `!pogo` Setup Guide & Interactive Admin Panel (`commands/pogo/pogo.py`, `slash_commands/pogo/pogo_admin.py`):**
   - Make `PogoCommand` (`!pogo`, alias `pogolink`) visible (`hidden=False`, `admin_only=False` for viewing):
     - **Member view:** Live guild status + caller's linked Pogo ID + step-by-step guide (`!pogoidset BCL-AOT-0154` -> post project with ID -> PogoBot congratulates -> Archy awards AC).
     - **Admin view (`is_rank_admin`):** Live status + full admin setup guide + `PogoSetupView` (timeout 180s, restricted to `is_rank_admin`):
       - **Toggle Enable/Disable** button
       - **Toggle Announcements** button
       - **Set Reward (AC)** button -> `discord.ui.Modal`
       - **Set PogoBot ID** button -> `discord.ui.Modal` (accepts numeric ID or `auto`) + **Auto-Detect PogoBot** button (scans guild members/bots for `"pogo"` in name)
       - **Channel Select** (`discord.ui.ChannelSelect`) -> sets `announce_channel_id` (plus **Use Same Channel** reset button)
     - Text subcommands remain supported: `!pogo start|stop`, `!pogo announce on|off`, `!pogo channel #ch|same`, `!pogo reward <n>`, `!pogo bot <id|auto>`, `!pogo link @user <pogo_id>`, `!pogo unlink <@user|pogo_id>`, `!pogo links`.
     - Slash `/pogo_admin` mirrors `setup` (launches `PogoSetupView`), `announce`, `channel`, `link`, `unlink`, `links` alongside existing subcommands.

---

### Track 3: Shop Secrets & John the Ripper (`shop/store.py`, `shop/secrets.py`, `shop/preview.py`, `shop/john_the_ripper.py`, `commands/shop/rip.py`, `slash_commands/shop/rip.py`, `assets/john_the_ripper.png`, `config/settings.json`)
1. **3 Secrets & Revealed `secret_1` (`shop/store.py`):**
   - Keep 3 items in `category = "secret"` (`max_quantity = 1`, `enabled = 1`):
     - `("secret_1", "John the Ripper", 800, "Revealed Secret #1: Unlocks `rip @username` to steal 5-10% wallet AC at 40% success. Limit: 1 per user.", "secret", 1, 1)`
     - `("secret_2", "Secret Two", 777, "Mystery element to be revealed later. Limit: 1 per user.", "secret", 1, 1)`
     - `("secret_3", "Secret Three", 777, "Mystery element to be revealed later. Limit: 1 per user.", "secret", 1, 1)`
   - Because `ShopStore._init_db()` upserts `DEFAULT_SHOP_ITEMS` on `item_id` conflict and `get_item()` queries `lower(item_id) = ? OR lower(name) = ?`, both `!buy secret_1` and `!buy John the Ripper` work without breaking `user_inventory` foreign keys.
2. **Custom Icon & Shop Preview (`assets/john_the_ripper.png` + `shop/preview.py`):**
   - Save uploaded image (`uploaded_media_1797233703710.png`) to `assets/john_the_ripper.png`.
   - In `render_shop_preview_png(item, bg_path)`:
     - When `item_id == "secret_1"` (and `assets/john_the_ripper.png` exists), draw the John the Ripper icon inside the left preview icon frame `(42, 46, 162, 166)` (LANCZOS fit/contain on white/light-backed rounded tile so the black silhouette + typography remain sharp!) and display `JOHN THE RIPPER`, `Price: 800 AC   |   Limit: 1 per user`, and `ID: secret_1   |   Unlocks: rip @username (5-10% @ 40%)`.
     - For `secret_2` and `secret_3`, keep the red `?` mystery preview card.
3. **Dedicated Module (`shop/john_the_ripper.py`) & `shop/secrets.py`:**
   - Create `shop/john_the_ripper.py` with:
     - Constants: `JOHN_THE_RIPPER_ITEM_ID = "secret_1"`, `RIP_SUCCESS_RATE = 0.40`, `RIP_MIN_PERCENT = 5`, `RIP_MAX_PERCENT = 10`, `DEFAULT_RIP_COOLDOWN_SECONDS = 300`.
     - `has_john_the_ripper(shop_store, guild_id, user_id) -> bool`
     - `handle_rip(shop_store, eco_ledger, guild_id, attacker, target, config, *, rng=None) -> discord.Embed`:
       1. Verify attacker owns `secret_1` (`has_john_the_ripper`); else return `"Locked Secret"` embed pointing to `shop` (`800 AC`).
       2. Reject targeting a bot or targeting yourself (`attacker.id == target.id`).
       3. Verify victim's current `wallet > 0` before consuming cooldown (`"Target's wallet is empty."`).
       4. Atomically check/set persistent `"rip"` cooldown via `eco_ledger.check_and_set_cooldown(guild_id, attacker.id, "rip", cooldown_seconds)` (configurable via `eco_rip_cooldown_seconds` in `config/settings.json`, default `300` seconds).
       5. Roll `(rng or random).random() < 0.40`:
          - **Success (40%):** Pick `pct = (rng or random).randint(5, 10)` and execute atomic wallet steal inside `EcoLedger.steal_wallet_percent(guild_id, victim.id, attacker.id, pct, note=...)` (`BEGIN IMMEDIATE`, reads victim `wallet`, computes `stolen = max(1, (wallet * pct) // 100)`, debits victim, credits attacker, logs `tx_type="rip"`). Return `"John the Ripper - Heist Success"` embed showing stolen AC, percentage, and attacker's new wallet!
          - **Failure (60%):** 0 AC stolen; return `"John the Ripper - Caught in the Fog"` embed showing 0 AC stolen and cooldown duration.
   - Hook `shop/secrets.py` (`on_secret_1` -> delegates to `shop/john_the_ripper.py`).
4. **Commands (`commands/shop/rip.py` & `slash_commands/shop/rip.py`):**
   - Prefix `commands/shop/rip.py` (`name="rip"`, `aliases=["jtr"]`, `usage="rip @user"`, `category="Shop"`): resolves member via `resolve_member`, calls `handle_rip(...)`, replies with embed.
   - Slash `slash_commands/shop/rip.py` (`/rip target:@user`): mirrors prefix behavior cleanly.

---

## Specification

### Inputs
| Input | Type | Required | Constraints | Default |
|---|---|---|---|---|
| `time_limit` (challenge/solo) | `str` / Choice | No | `none`, `3m`, `5m`, `10m`, `15m`, `30m`, or `<1..180>m` | `None` (no limit) |
| `move_text` (DM / command) | `str` | Yes (on move) | Legal SAN, UCI, `e2 e4`, or 2-step `c3` then `c4` | — |
| `pogo_id` (`pogoidset`) | `str` | No (if checking) | 2–64 chars, no whitespace, normalized uppercase | — |
| `announce` (`pogo`) | `bool` | No | Per-guild toggle (`on`/`off`) | `True` |
| `announce_channel` (`pogo`) | TextChannel / `None` | No | Channel in same guild or `same` (`None`) | `None` (same channel) |
| `target` (`rip`) | Member / token | Yes | Human member in same guild, `!= author` | — |

### Outputs & Edge Cases
| Case | Expected Behaviour |
|---|---|
| DM typed move / `resign` / `board` / `claim draw` | Processed by `ChessPlugin` without `TypeError`; `resign` ends game & posts to DMs + channel. |
| Checkmate / Stalemate / Insufficient material | `finalize_game` sets `finished=True`, cancels timer, marks SQLite row finished, records PvP rank, disables DM buttons, sends DMs + channel finish embed with board. |
| Bot restarts mid-chess-game (timed or untimed) | `restore_active_games` reloads `ChessGame` from `data/chess.db`, reschedules remaining timer (or immediately resolves expired timer), and `DynamicItem` DM buttons remain clickable. |
| Threefold repetition / 50-move rule | `DMGameView` offers **Claim Draw** button (and typed `claim draw`) when `board.can_claim_draw()` is True. |
| Timer expires mid-game | Under `game._lock`, calculates remaining board material (`P=1,N=3,B=3,R=5,Q=9`), declares winner (or draw if tied), sends final board PNG to both DMs & channel. |
| Move and timer race simultaneously | `game._lock` ensures exactly one wins; second sees `game.finished == True` and exits cleanly. |
| Solo AI (`black_id=0`) checkmate / draw offer / resign | Displays `"Archy AI"` (never `<@0>`), skips `chess_weekly_ranks.json`, rejects draw offers cleanly without `fetch_user(0)`. |
| User closed DMs during PvP update | `send_board_to_player` catches `discord.HTTPException`, logs warning, still delivers to opponent and guild channel. |
| PogoBot replies `"Great going, Ranveer... #5"` to message containing linked `BCL-AOT-0154` | Extracts `BCL-AOT-0154` from referenced message, resolves Discord user via `pogo_user_links`, learns `Ranveer...` as `pogo_name`, credits AC once, posts congrats embed tagging `<@uid>`. |
| PogoBot replies to message with *unregistered* `BCL-AOT-0154` | Does not mis-credit `ref_msg.author`; if `announce` is on, posts prompt to run `!pogoidset BCL-AOT-0154` without marking `message_id` rewarded. |
| Two users try `!pogoidset BCL-AOT-0154` | Second user receives error embed (`Already linked to another member`) unless first user clears or admin unlinks. |
| `!rip @user` without owning `John the Ripper` | Rejected cleanly with `"Locked Secret"` embed (`800 AC` in shop). |
| `!rip @user` when owning `secret_1` | 40% chance steals 5–10% (min 1 AC) atomically from target's wallet; 60% fails with 0 AC; target's empty wallet or bot/self target does not consume cooldown. |
| `ShopView` preview for `secret_1` | Renders `assets/john_the_ripper.png` icon and `800 AC` details cleanly. |

### Acceptance Criteria
- [ ] Typed DM moves (`e4`, `Qh4#`, `e2 e4`, two-step `c3` then `c4`), `resign`, `board`, and `claim draw` work via `ChessPlugin.on_message` without raising `TypeError`.
- [ ] Button moves and text moves ending in checkmate, stalemate, insufficient material, or claimed threefold/50-move draw mark `game.finished = True`, clear active games, cancel timers, update weekly PvP ranks (excluding Solo AI), and notify DMs + channel.
- [ ] Active chess games (board FEN, moves, players, channel, `ends_at`) persist in `data/chess.db` (`ChessStore`), restore on bot startup with remaining timers (or immediate expiration resolution), and keep `DynamicItem` DM buttons functional across restarts.
- [ ] Timed games support selecting presets (`none`, `3m`, `5m`, `10m`, `15m`, `30m`, custom minutes) in commands and `ChallengeView`, display live countdowns, and decide winner by material score (or draw on tie) upon expiration.
- [ ] PvP DM moves post fresh channel messages containing `board.png` and player move narration (`<@uid> (White/Black) played ...`) in `guild_channel_id`.
- [ ] `pogoidset <id>` stores/updates/clears `pogo_id <-> discord_user_id` uniquely per guild and resolves PogoBot rewards both from referenced message IDs (`BCL-AOT-0154`) and PogoBot message text/embeds.
- [ ] `!pogo` renders a real-time setup guide for all users and an interactive `PogoSetupView` + subcommands for admins, persisting per-guild `announce` and `announce_channel_id` and posting congratulation embeds when enabled.
- [ ] Shop keeps 3 secrets with `secret_1` revealed as `John the Ripper` (`800 AC`), renders `assets/john_the_ripper.png` in `ShopView`, and dedicated `shop/john_the_ripper.py` + `!rip @user` (and `/rip`) steal 5–10% wallet AC at 40% success rate with cooldown.
- [ ] All automated tests pass cleanly after final edits, and `v2.5` tag + GitHub release are published.

### Out of Scope
- Replaying or browsing archived finished chess games from SQLite.
- Per-player Fischer clocks or time-increment controls.
- Revealing `secret_2` or `secret_3`.

## Decisions
- **Chess Approach C:** Persist active chess games & timers in SQLite across restarts using `ChessStore` + `discord.ui.DynamicItem` (chosen by user).
- **Match timer mode:** Shared total match timer with remaining board material tiebreak (chosen by user).
- **Channel updates:** Fresh message with `board.png` + move narration on each PvP move (chosen by user).
- **Pogo ID scanning:** Extract Pogo ID tokens anywhere in the replied-to project post or PogoBot message (clarified by user with `BCL-AOT-0154` example and screenshot).
- **John the Ripper (`secret_1`):** Revealed at `800 AC` using uploaded icon, unlocking `!rip @username` (`5–10%` at `40%` success rate) in dedicated module `shop/john_the_ripper.py` (user requested, price `800 AC` + Option A).
- **Agent's call — Material piece values:** `PAWN=1, KNIGHT=3, BISHOP=3, ROOK=5, QUEEN=9`.
- **Agent's call — Channel board perspective:** White at bottom for consistent spectator reading in guild channel updates.
- **Agent's call — Solo AI weekly ranks & channel feed:** Exclude Solo AI (`black_id=0`) from `chess_weekly_ranks.json` and post only start/finish in guild channels for Solo AI.
- **Agent's call — Pogo unlinked ID mediation:** If an explicit `BCL-...` / `Member : <ID>` token is present and not yet linked in `pogo_user_links`, do not fall back to `ref_msg.author`; prompt to run `!pogoidset <ID>` instead (posts without a Pogo ID still fall back to `ref_msg.author`).
- **Agent's call — Pogo per-guild announce default:** Default `announce = True` in `pogo_settings` (configurable per guild via `!pogo` / `/pogo_admin`), overriding global `pogo_announce: false` in `config/settings.json`.
- **Agent's call — Pogo ID normalization:** Trim whitespace and uppercase `pogo_id` for storage and case-insensitive matching.
- **Agent's call — `rip` cooldown & slash parity:** Add configurable `eco_rip_cooldown_seconds: 300` (5 min) in `config/settings.json` to prevent infinite spamming, plus matching `/rip` slash command alongside `!rip`.

## Sources
- Installed `discord.py==2.7.1` (`discord.abc.Messageable.send`, `discord.utils.format_dt`, `discord.ui.DynamicItem`, `commands.Bot.add_dynamic_items`, `Guild.query_members`, inspected 2026-12-14).
- Installed `chess==2.0.0` (`python-chess`, GPL-3.0-or-later, `Board.is_game_over`, `Board.outcome`, `Board.can_claim_draw`, inspected 2026-12-14).
- In-repo precedents: `chess/service.py`, `plugins/chess_plugin.py`, `pogo_link/store.py`, `pogo_link/watcher.py`, `shop/store.py`, `shop/secrets.py`, `shop/preview.py`, `shop/view.py`, `eco/ledger.py`, `commands/rank/rank.py` (inspected 2026-12-14).
