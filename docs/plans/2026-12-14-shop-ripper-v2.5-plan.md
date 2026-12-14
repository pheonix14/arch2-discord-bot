# Shop Secrets & John the Ripper V2.5 Implementation Plan

> For the executing agent: use godmode:inline-execution or godmode:delegated-execution
> to run this plan task by task. Steps use checkboxes for tracking.

**Goal:** Keep 3 shop secrets, reveal `secret_1` as **John the Ripper** (`800 AC`) with the user's icon (`assets/john_the_ripper.png`), and add `shop/john_the_ripper.py` + `rip @username` (`5–10%` wallet AC steal at `40%` success rate).
**Design:** `docs/plans/2026-12-14-chess-and-pogo-v2.5-design.md`
**Architecture:** Add atomic `EcoLedger.steal_wallet_percent` in `eco/ledger.py`, update `DEFAULT_SHOP_ITEMS` in `shop/store.py` (`secret_1` -> `John the Ripper`, `800 AC`, leaving `secret_2` & `secret_3`), render `assets/john_the_ripper.png` in `shop/preview.py`, implement `shop/john_the_ripper.py` wired to `shop/secrets.py`, and expose `!rip` + `/rip`.
**Stack:** Python 3.13.14, `discord.py==2.7.1`, `pillow>=10.0.0`, `pytest==9.1.1`, SQLite3.

## Global Constraints
- Price for `John the Ripper` (`secret_1`) MUST be `800` AC; keep 3 secrets total (`secret_1`, `secret_2`, `secret_3`).
- `max_quantity = 1` per user; atomic ledger transactions (`BEGIN IMMEDIATE`).
- Preserve existing `user_inventory` foreign key references to `secret_1`.

## Review Focus
1. **Target with very small wallet (1–9 AC):** Pinned to Task 10 — test `5–10%` steal yields at least `1 AC` (capped at victim wallet) without crashing `CHECK(amount > 0)`.
2. **Target with 0 AC wallet or bot/self target:** Pinned to Task 10 — test cooldown is NOT consumed when target is invalid or broke.
3. **Shop preview rendering when `assets/john_the_ripper.png` loads:** Pinned to Task 9 — test `render_shop_preview_png` returns valid PNG bytes for `secret_1` and still renders `?` for `secret_2`/`secret_3`.

## Sources
- In-repo `eco/ledger.py`, `shop/store.py`, `shop/secrets.py`, `shop/preview.py`, `commands/shop/buy.py`, `slash_commands/shop/buy.py` (inspected 2026-12-14).

## File Map
| File | Action | Responsibility |
|---|---|---|
| `assets/john_the_ripper.png` | Create | Copied user-supplied icon for `John the Ripper` |
| `eco/ledger.py` | Modify | Add atomic `steal_wallet_percent` method |
| `shop/store.py` | Modify | Update `secret_1` (`John the Ripper`, `800` AC) while keeping `secret_2` & `secret_3` |
| `shop/preview.py` | Modify | Render `assets/john_the_ripper.png` on `secret_1` shop preview card |
| `shop/john_the_ripper.py` | Create | Dedicated module with ownership check, cooldown, 40% roll, 5–10% steal |
| `shop/secrets.py` | Modify | Wire `on_secret_1` -> `shop.john_the_ripper` |
| `commands/shop/rip.py` | Create | Prefix `!rip @user` command |
| `slash_commands/shop/rip.py` | Create | Slash `/rip @user` command |
| `config/settings.json` | Modify | Add `"eco_rip_cooldown_seconds": 300` |
| `README.md` | Modify | Document V2.5 chess timer/channel updates, Pogo mediator, and John the Ripper |
| `RELEASE_NOTES.md` | Modify | Write V2.5 release notes |
| `tests/test_shop_ripper.py` | Create | Tests for catalog, preview icon, atomic steal, 40% rate, cooldowns, and commands |

---

### Task 9: `EcoLedger.steal_wallet_percent`, Catalog Reveal (`800 AC`), Icon Asset & Preview

**Files:**
- Create: `assets/john_the_ripper.png`
- Modify: `eco/ledger.py:225-235`
- Modify: `shop/store.py:62-90`
- Modify: `shop/preview.py:13-45`
- Test: `tests/test_shop_ripper.py`

**Covers:** Acceptance criterion 8 (catalog, 3 secrets, `800 AC`, icon preview).

- [ ] **Step 1: Write failing tests for 3 secrets, `John the Ripper` at `800 AC`, preview PNG, and `steal_wallet_percent`**

Create `tests/test_shop_ripper.py`:
```python
from PIL import Image
from eco.ledger import EcoLedger, EconomyError
from shop.store import ShopStore
from shop.preview import render_shop_preview_png
import pytest


def test_shop_has_three_secrets_with_john_the_ripper_at_800(tmp_path):
    store = ShopStore(str(tmp_path / "shop.db"))
    secrets = store.list_items(only_enabled=True, category="secret")
    assert len(secrets) == 3
    item = store.get_item("John the Ripper")
    assert item is not None
    assert item["item_id"] == "secret_1"
    assert item["price"] == 800
    assert item["max_quantity"] == 1

    buf = render_shop_preview_png(item, "")
    img = Image.open(buf)
    assert img.size == (720, 220)


def test_eco_ledger_steal_wallet_percent_atomic(tmp_path):
    ledger = EcoLedger(str(tmp_path / "eco.db"))
    ledger.credit(1, 20, 1000, "test", "seed")
    stolen, thief_acc, victim_acc = ledger.steal_wallet_percent(1, 20, 10, 7, note="rip")
    assert stolen == 70
    assert thief_acc["wallet"] == 70
    assert victim_acc["wallet"] == 930

    # Small wallet (5 AC) still steals at least 1 AC
    ledger.credit(1, 30, 5, "test", "seed")
    stolen_small, _, _ = ledger.steal_wallet_percent(1, 30, 10, 5, note="rip")
    assert stolen_small == 1

    with pytest.raises(EconomyError):
        ledger.steal_wallet_percent(1, 99, 10, 10, note="empty")
```

- [ ] **Step 2: Run and confirm failure**
Run: `python -m pytest tests/test_shop_ripper.py -v`
Expected: FAIL (`AssertionError` on name/price and `AttributeError: steal_wallet_percent`).

- [ ] **Step 3: Copy icon, implement `steal_wallet_percent`, update `DEFAULT_SHOP_ITEMS` and `render_shop_preview_png`**
- Copy `C:\Users\Roset\.gemini\antigravity-cli\brain\e345a463-653d-49bb-bfd9-66e78262b885\.user_uploaded\uploaded_media_1797233703710.png` to `assets/john_the_ripper.png`.
- Implement `steal_wallet_percent` in `eco/ledger.py`, update `secret_1` in `shop/store.py` (`800` AC, `John the Ripper`), update `shop/preview.py` to draw `assets/john_the_ripper.png` for `secret_1`.

- [ ] **Step 4: Run and confirm pass**
Run: `python -m pytest tests/test_shop_ripper.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**
`git add assets/john_the_ripper.png eco/ledger.py shop/store.py shop/preview.py tests/test_shop_ripper.py && git commit -m "feat(shop): reveal John the Ripper (secret_1) at 800 AC with icon and atomic steal"`

---

### Task 10: Dedicated `shop/john_the_ripper.py`, `shop/secrets.py` Hook, `!rip` & `/rip`

**Files:**
- Create: `shop/john_the_ripper.py`
- Modify: `shop/secrets.py:1-23`
- Create: `commands/shop/rip.py`
- Create: `slash_commands/shop/rip.py`
- Modify: `config/settings.json` (`"eco_rip_cooldown_seconds": 300`)
- Test: `tests/test_shop_ripper.py`

**Covers:** Acceptance criterion 8 (plus Review Focus #1, #2).

- [ ] **Step 1: Write failing tests for `handle_rip` ownership check, 40% roll, 5–10% steal, failure roll, cooldown preservation on invalid target, and `SECRET_HANDLERS["secret_1"]`**

- [ ] **Step 2: Run and confirm failure**
Run: `python -m pytest tests/test_shop_ripper.py -k "rip" -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'shop.john_the_ripper'`).

- [ ] **Step 3: Implement `shop/john_the_ripper.py`, wire `shop/secrets.py`, create `commands/shop/rip.py` and `slash_commands/shop/rip.py`, add config key**

- [ ] **Step 4: Run and confirm pass + `ruff check`**
Run: `python -m pytest tests/test_shop_ripper.py -v && python -m ruff check shop/ eco/ commands/shop/ slash_commands/shop/`
Expected: PASS, 0 ruff errors.

- [ ] **Step 5: Commit**
`git add shop/john_the_ripper.py shop/secrets.py commands/shop/rip.py slash_commands/shop/rip.py config/settings.json tests/test_shop_ripper.py && git commit -m "feat(shop): add John the Ripper module and rip @username command"`

---

### Task 11: Docs, Release Notes & Full Suite Baseline Check

**Files:**
- Modify: `RELEASE_NOTES.md`
- Modify: `README.md`

- [ ] **Step 1: Update `RELEASE_NOTES.md` and `README.md` for V2.5**
- [ ] **Step 2: Run full test suite and linters (`pytest`, `ruff`, `mypy`)**
- [ ] **Step 3: Commit docs**
`git add RELEASE_NOTES.md README.md && git commit -m "docs: update README and RELEASE_NOTES for V2.5"`
