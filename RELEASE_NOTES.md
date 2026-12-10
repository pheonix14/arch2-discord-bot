# Release Notes — V2

## What's New in V2
- **Real-Time DM Chess**:
  - Challenge other players (`/chess challenge @user` or `@Archy chess @user`) and play in real time through DMs with live PNG board rendering.
  - **Solo AI Mode**: Play against Archy's built-in chess AI (`/chess solo [easy|medium|hard]` or `@Archy chess solo [easy|medium|hard]`).
  - **Weekly Chess Ranks**: Weekly leaderboard tracking wins, draws, losses, and points (`/chess rank` or `@Archy chess rank`).
- **Games Channel Filter**:
  - Configure allowed channels per game (`/games filter <game> [#channel]`, `/games unfilter`, `/games list`).
- **Universal Pagination (`n` / `p`) & Shop Fix**:
  - Added universal `n` (next) and `p` (previous) prefix commands for active paginated menus.
  - Fixed `"archy didn't respond in time"` in `ShopView` by deferring interactions before rendering previews.
- **Auto-Delete Unknown Command Messages**:
  - Unknown command replies now auto-delete after 10 seconds.
