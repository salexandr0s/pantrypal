#!/usr/bin/env python3
"""
Local storage manager for Pantry Pal
Handles atomic JSON file operations with schema versioning
"""

import os
import json
import uuid
import shutil
from pathlib import Path
from datetime import datetime, date
from typing import Dict, List, Optional, Any
from contextlib import contextmanager

try:
    from config import (
        DATA_DIR, PANTRY_STATE_FILE, SHELF_LIFE_FILE,
        FILE_PERMISSIONS, SCHEMA_VERSION,
        STATUS_ACTIVE, STATUS_PARTIAL, STATUS_CONSUMED, STATUS_TRASHED, STATUS_FROZEN,
        MULTI_USE_INITIAL_PROBABILITY, MULTI_USE_DECAY_PER_DAY, MULTI_USE_FLOOR,
        DEFAULT_TIMEZONE, DEFAULT_REMINDER_MODE, DEFAULT_EXPIRY_WARNING_DAYS
    )
except ImportError:
    # Fallback defaults
    DATA_DIR = Path.home() / '.config' / 'clawdbot-pantry'
    PANTRY_STATE_FILE = DATA_DIR / 'pantry_state.json'
    SHELF_LIFE_FILE = DATA_DIR / 'shelf_life.json'
    FILE_PERMISSIONS = 0o600
    SCHEMA_VERSION = 1
    STATUS_ACTIVE = "active"
    STATUS_PARTIAL = "partial"
    STATUS_CONSUMED = "consumed"
    STATUS_TRASHED = "trashed"
    STATUS_FROZEN = "frozen"
    MULTI_USE_INITIAL_PROBABILITY = 0.95
    MULTI_USE_DECAY_PER_DAY = 0.002
    MULTI_USE_FLOOR = 0.2
    DEFAULT_TIMEZONE = "UTC"
    DEFAULT_REMINDER_MODE = "daily"
    DEFAULT_EXPIRY_WARNING_DAYS = 2


def ensure_data_dir() -> None:
    """Ensure data directory exists with proper permissions"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def atomic_write(filepath: Path, data: Dict) -> None:
    """Write JSON file atomically (write to temp, then rename)"""
    ensure_data_dir()
    temp_path = filepath.with_suffix('.tmp')

    try:
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)

        # Set permissions before moving
        os.chmod(temp_path, FILE_PERMISSIONS)

        # Atomic rename
        shutil.move(str(temp_path), str(filepath))

    except Exception:
        # Clean up temp file if it exists
        if temp_path.exists():
            temp_path.unlink()
        raise


def read_json(filepath: Path) -> Optional[Dict]:
    """Read JSON file, return None if doesn't exist"""
    if not filepath.exists():
        return None

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def get_empty_state() -> Dict:
    """Return empty pantry state structure"""
    return {
        "version": SCHEMA_VERSION,
        "userPrefs": {
            "timezone": DEFAULT_TIMEZONE,
            "reminderMode": DEFAULT_REMINDER_MODE,
            "expiryWarningDays": DEFAULT_EXPIRY_WARNING_DAYS,
            "cuisineBias": [],
            "diet": None,
            "allergies": [],
            "dislikes": []
        },
        "staples": {},
        "batches": [],
        "itemsIndex": {},
        "lastReminderAt": None,
        "undoStack": []
    }


def load_state() -> Dict:
    """Load pantry state from file, creating if needed"""
    state = read_json(PANTRY_STATE_FILE)

    if state is None:
        state = get_empty_state()
        save_state(state)
        return state

    # Migration stub - upgrade schema if needed
    state = migrate_state(state)

    return state


def save_state(state: Dict) -> None:
    """Save pantry state to file atomically"""
    atomic_write(PANTRY_STATE_FILE, state)


def migrate_state(state: Dict) -> Dict:
    """Migrate state to current schema version"""
    current_version = state.get("version", 0)

    if current_version < 1:
        # v0 -> v1: Add missing fields
        if "userPrefs" not in state:
            state["userPrefs"] = get_empty_state()["userPrefs"]
        if "staples" not in state:
            state["staples"] = {}
        if "batches" not in state:
            state["batches"] = []
        if "itemsIndex" not in state:
            state["itemsIndex"] = {}
        if "lastReminderAt" not in state:
            state["lastReminderAt"] = None
        if "undoStack" not in state:
            state["undoStack"] = []
        state["version"] = 1

    # Future migrations would go here
    # if current_version < 2:
    #     ...

    return state


@contextmanager
def state_context():
    """Context manager for loading, modifying, and saving state"""
    state = load_state()
    try:
        yield state
        save_state(state)
    except Exception:
        # Don't save on error
        raise


# ============================================================================
# Batch Operations
# ============================================================================

def generate_batch_id() -> str:
    """Generate unique batch ID"""
    return str(uuid.uuid4())[:8]


def generate_item_id() -> str:
    """Generate unique item ID"""
    return str(uuid.uuid4())[:12]


def add_batch(state: Dict, batch: Dict) -> str:
    """Add a new batch to state, return batch ID"""
    batch_id = generate_batch_id()
    batch["id"] = batch_id
    batch["addedAt"] = datetime.now().isoformat()

    # Add IDs to lines if not present
    for line in batch.get("lines", []):
        if "id" not in line:
            line["id"] = generate_item_id()

    state["batches"].append(batch)

    # Push to undo stack (keep last 5)
    state["undoStack"].append({
        "action": "add_batch",
        "batchId": batch_id,
        "timestamp": datetime.now().isoformat()
    })
    state["undoStack"] = state["undoStack"][-5:]

    return batch_id


def get_batch(state: Dict, batch_id: str) -> Optional[Dict]:
    """Get batch by ID"""
    for batch in state.get("batches", []):
        if batch.get("id") == batch_id:
            return batch
    return None


def remove_batch(state: Dict, batch_id: str) -> bool:
    """Remove batch by ID"""
    batches = state.get("batches", [])
    for i, batch in enumerate(batches):
        if batch.get("id") == batch_id:
            batches.pop(i)
            return True
    return False


def undo_last_add(state: Dict) -> Optional[Dict]:
    """Undo the last batch add, return removed batch or None"""
    if not state.get("undoStack"):
        return None

    last_action = state["undoStack"].pop()
    if last_action.get("action") == "add_batch":
        batch_id = last_action.get("batchId")
        batch = get_batch(state, batch_id)
        if batch:
            remove_batch(state, batch_id)
            return batch

    return None


# ============================================================================
# Item Operations
# ============================================================================

def get_all_items(state: Dict, include_inactive: bool = False) -> List[Dict]:
    """Get all items across all batches"""
    items = []
    active_statuses = [STATUS_ACTIVE, STATUS_PARTIAL, STATUS_FROZEN]

    for batch in state.get("batches", []):
        for line in batch.get("lines", []):
            if include_inactive or line.get("status") in active_statuses:
                # Add batch context
                item = line.copy()
                item["batchId"] = batch.get("id")
                item["batchAddedAt"] = batch.get("addedAt")
                items.append(item)

    return items


def get_item_by_id(state: Dict, item_id: str) -> Optional[Dict]:
    """Get item by ID"""
    for batch in state.get("batches", []):
        for line in batch.get("lines", []):
            if line.get("id") == item_id:
                return line
    return None


def find_items_by_canonical(state: Dict, canonical: str,
                            active_only: bool = True) -> List[Dict]:
    """Find all items matching canonical name"""
    items = []
    active_statuses = [STATUS_ACTIVE, STATUS_PARTIAL, STATUS_FROZEN]

    for batch in state.get("batches", []):
        for line in batch.get("lines", []):
            if line.get("canonical") == canonical:
                if not active_only or line.get("status") in active_statuses:
                    item = line.copy()
                    item["batchId"] = batch.get("id")
                    items.append(item)

    return items


def update_item_status(state: Dict, item_id: str, new_status: str) -> bool:
    """Update item status"""
    for batch in state.get("batches", []):
        for line in batch.get("lines", []):
            if line.get("id") == item_id:
                line["status"] = new_status
                line["statusChangedAt"] = datetime.now().isoformat()
                return True
    return False


def mark_item_used(state: Dict, canonical_or_id: str) -> bool:
    """Mark item as consumed (by canonical name or ID)"""
    # Try by ID first
    if update_item_status(state, canonical_or_id, STATUS_CONSUMED):
        return True

    # Try by canonical name (use oldest active item)
    items = find_items_by_canonical(state, canonical_or_id, active_only=True)
    if items:
        # Sort by expiry date (soonest first)
        items.sort(key=lambda x: x.get("expiryDate", "9999"))
        return update_item_status(state, items[0]["id"], STATUS_CONSUMED)

    return False


def mark_item_trashed(state: Dict, canonical_or_id: str) -> bool:
    """Mark item as trashed"""
    if update_item_status(state, canonical_or_id, STATUS_TRASHED):
        return True

    items = find_items_by_canonical(state, canonical_or_id, active_only=True)
    if items:
        items.sort(key=lambda x: x.get("expiryDate", "9999"))
        return update_item_status(state, items[0]["id"], STATUS_TRASHED)

    return False


def freeze_item(state: Dict, canonical_or_id: str,
                extension_days: int = 90) -> bool:
    """Move item to freezer, extending expiry"""
    # Find the item
    item = get_item_by_id(state, canonical_or_id)
    if not item:
        items = find_items_by_canonical(state, canonical_or_id, active_only=True)
        if items:
            items.sort(key=lambda x: x.get("expiryDate", "9999"))
            item = items[0]
        else:
            return False

    # Update storage and status
    item["storage"] = "freezer"
    item["status"] = STATUS_FROZEN
    item["frozenAt"] = datetime.now().isoformat()

    # Extend expiry
    if item.get("expiryDate"):
        try:
            current_expiry = datetime.fromisoformat(item["expiryDate"]).date()
            new_expiry = current_expiry + date.today() - date.today()  # Keep relative
            # Actually extend from today
            new_expiry = date.today() + __import__('datetime').timedelta(days=extension_days)
            item["expiryDate"] = new_expiry.isoformat()
            item["expiryConfidence"] = "med"
            item["notes"] = (item.get("notes", "") + " Frozen.").strip()
        except (ValueError, TypeError):
            pass

    return True


# ============================================================================
# Multi-Use Items Index
# ============================================================================

def update_items_index(state: Dict, canonical: str, is_multi_use: bool = False) -> None:
    """Update or add item to the index"""
    index = state.setdefault("itemsIndex", {})

    if canonical not in index:
        index[canonical] = {
            "likelyHave": MULTI_USE_INITIAL_PROBABILITY if is_multi_use else 0.0,
            "lastSeen": datetime.now().isoformat(),
            "type": "multi_use" if is_multi_use else "regular",
            "timesAdded": 1
        }
    else:
        index[canonical]["lastSeen"] = datetime.now().isoformat()
        index[canonical]["timesAdded"] = index[canonical].get("timesAdded", 0) + 1
        if is_multi_use:
            index[canonical]["likelyHave"] = MULTI_USE_INITIAL_PROBABILITY


def decay_multi_use_items(state: Dict) -> None:
    """Apply daily decay to multi-use item probabilities"""
    index = state.get("itemsIndex", {})
    today = date.today()

    for canonical, data in index.items():
        if data.get("type") != "multi_use":
            continue

        last_seen_str = data.get("lastSeen")
        if not last_seen_str:
            continue

        try:
            last_seen = datetime.fromisoformat(last_seen_str).date()
            days_since = (today - last_seen).days

            if days_since > 0:
                decay = days_since * MULTI_USE_DECAY_PER_DAY
                new_prob = max(MULTI_USE_FLOOR, data.get("likelyHave", 0) - decay)
                data["likelyHave"] = new_prob
        except (ValueError, TypeError):
            pass


def mark_out_of_item(state: Dict, canonical: str) -> None:
    """Mark that user is out of a multi-use item"""
    index = state.get("itemsIndex", {})
    if canonical in index:
        index[canonical]["likelyHave"] = 0.0
        index[canonical]["markedOutAt"] = datetime.now().isoformat()


def confirm_still_have(state: Dict, canonical: str) -> None:
    """Confirm user still has a multi-use item"""
    index = state.get("itemsIndex", {})
    if canonical in index:
        index[canonical]["likelyHave"] = MULTI_USE_INITIAL_PROBABILITY
        index[canonical]["lastSeen"] = datetime.now().isoformat()


# ============================================================================
# User Preferences
# ============================================================================

def get_user_prefs(state: Dict) -> Dict:
    """Get user preferences"""
    return state.get("userPrefs", get_empty_state()["userPrefs"])


def set_user_pref(state: Dict, key: str, value: Any) -> None:
    """Set a user preference"""
    if "userPrefs" not in state:
        state["userPrefs"] = get_empty_state()["userPrefs"]
    state["userPrefs"][key] = value


def get_reminder_mode(state: Dict) -> str:
    """Get reminder mode"""
    return get_user_prefs(state).get("reminderMode", DEFAULT_REMINDER_MODE)


def set_reminder_mode(state: Dict, mode: str) -> None:
    """Set reminder mode (daily, critical, off)"""
    if mode in ("daily", "critical", "off"):
        set_user_pref(state, "reminderMode", mode)


# ============================================================================
# Staples Management
# ============================================================================

def get_staples(state: Dict) -> Dict[str, bool]:
    """Get enabled staples"""
    return state.get("staples", {})


def set_staple(state: Dict, canonical: str, enabled: bool = True) -> None:
    """Enable or disable a staple"""
    if "staples" not in state:
        state["staples"] = {}
    state["staples"][canonical] = enabled


# ============================================================================
# Shelf Life Data
# ============================================================================

def load_shelf_life() -> Dict:
    """Load shelf life data from config file"""
    # First try user's custom file in data dir
    user_file = DATA_DIR / 'shelf_life.json'
    if user_file.exists():
        data = read_json(user_file)
        if data:
            return data

    # Fall back to bundled config
    bundled_file = Path(__file__).parent.parent / 'config' / 'shelf_life.json'
    if bundled_file.exists():
        data = read_json(bundled_file)
        if data:
            return data

    # Ultimate fallback
    return {
        "version": 1,
        "items": {},
        "category_defaults": {
            "meat": {"fridge": 2, "freezer": 120},
            "dairy": {"fridge": 7, "freezer": 30},
            "produce": {"fridge": 5, "freezer": 180, "pantry": 7},
            "pantry": {"pantry": 365, "fridge": 180},
            "frozen": {"freezer": 180},
            "other": {"fridge": 7, "freezer": 90, "pantry": 30}
        },
        "synonyms": {}
    }


def get_shelf_life_days(canonical: str, storage: str, shelf_data: Dict = None) -> int:
    """Get shelf life in days for an item"""
    if shelf_data is None:
        shelf_data = load_shelf_life()

    items = shelf_data.get("items", {})
    synonyms = shelf_data.get("synonyms", {})
    defaults = shelf_data.get("category_defaults", {})

    # Resolve synonyms
    lookup_name = synonyms.get(canonical, canonical)

    # Check specific item
    if lookup_name in items:
        item_data = items[lookup_name]
        if storage in item_data:
            return item_data[storage]

        # Try category default
        category = item_data.get("category", "other")
        if category in defaults and storage in defaults[category]:
            return defaults[category][storage]

    # Try generic category defaults
    for category, cat_defaults in defaults.items():
        if storage in cat_defaults:
            return cat_defaults[storage]

    # Ultimate fallback
    return 7


def is_multi_use_item(canonical: str, shelf_data: Dict = None) -> bool:
    """Check if item is a known multi-use item"""
    if shelf_data is None:
        shelf_data = load_shelf_life()

    items = shelf_data.get("items", {})
    synonyms = shelf_data.get("synonyms", {})

    lookup_name = synonyms.get(canonical, canonical)

    if lookup_name in items:
        return items[lookup_name].get("multi_use", False)

    return False


# ============================================================================
# Data Export/Reset
# ============================================================================

def reset_pantry(state: Dict, keep_prefs: bool = True) -> None:
    """Reset pantry data"""
    prefs = state.get("userPrefs", {}) if keep_prefs else {}

    new_state = get_empty_state()
    if keep_prefs:
        new_state["userPrefs"] = prefs

    state.clear()
    state.update(new_state)


def export_pantry_data(state: Dict) -> Dict:
    """Export pantry data in a portable format"""
    return {
        "exportedAt": datetime.now().isoformat(),
        "version": state.get("version", SCHEMA_VERSION),
        "itemCount": len(get_all_items(state, include_inactive=False)),
        "batches": state.get("batches", []),
        "userPrefs": state.get("userPrefs", {})
    }
