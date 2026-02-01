#!/usr/bin/env python3
"""
Tests for storage module
"""

import sys
import json
import tempfile
import shutil
from pathlib import Path
from datetime import datetime, date, timedelta

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

# Override data directory for tests
import config
_original_data_dir = config.DATA_DIR
_test_dir = None


def setup_test_dir():
    """Create temporary test directory"""
    global _test_dir
    _test_dir = Path(tempfile.mkdtemp(prefix='pantry_test_'))
    config.DATA_DIR = _test_dir
    config.PANTRY_STATE_FILE = _test_dir / 'pantry_state.json'
    config.SHELF_LIFE_FILE = _test_dir / 'shelf_life.json'


def teardown_test_dir():
    """Remove temporary test directory"""
    global _test_dir
    if _test_dir and _test_dir.exists():
        shutil.rmtree(_test_dir)
    config.DATA_DIR = _original_data_dir


# Import after config override
from storage import (
    load_state, save_state, get_empty_state,
    add_batch, get_batch, remove_batch,
    get_all_items, get_item_by_id, find_items_by_canonical,
    update_item_status, mark_item_used, mark_item_trashed, freeze_item,
    undo_last_add, get_user_prefs, set_user_pref,
    get_shelf_life_days, is_multi_use_item
)


class TestStateManagement:
    """Tests for state load/save"""

    def setup_method(self):
        setup_test_dir()

    def teardown_method(self):
        teardown_test_dir()

    def test_load_creates_new_state(self):
        state = load_state()
        assert state is not None
        assert "version" in state
        assert "batches" in state
        assert "userPrefs" in state

    def test_save_and_load(self):
        state = load_state()
        state["test_key"] = "test_value"
        save_state(state)

        loaded = load_state()
        assert loaded.get("test_key") == "test_value"

    def test_empty_state_structure(self):
        state = get_empty_state()
        assert state["version"] == 1
        assert isinstance(state["batches"], list)
        assert isinstance(state["userPrefs"], dict)
        assert isinstance(state["staples"], dict)
        assert isinstance(state["itemsIndex"], dict)


class TestBatchOperations:
    """Tests for batch add/remove"""

    def setup_method(self):
        setup_test_dir()

    def teardown_method(self):
        teardown_test_dir()

    def test_add_batch(self):
        state = load_state()
        batch = {
            "source": {"type": "manual", "model": "local", "confidence": "high"},
            "lines": [
                {"canonical": "chicken_breast", "name": "Chicken Breast", "status": "active"}
            ]
        }

        batch_id = add_batch(state, batch)

        assert batch_id is not None
        assert len(state["batches"]) == 1
        assert state["batches"][0]["id"] == batch_id

    def test_get_batch(self):
        state = load_state()
        batch = {
            "source": {"type": "manual"},
            "lines": [{"canonical": "spinach", "name": "Spinach", "status": "active"}]
        }

        batch_id = add_batch(state, batch)
        retrieved = get_batch(state, batch_id)

        assert retrieved is not None
        assert retrieved["id"] == batch_id

    def test_remove_batch(self):
        state = load_state()
        batch = {
            "source": {"type": "manual"},
            "lines": []
        }

        batch_id = add_batch(state, batch)
        assert len(state["batches"]) == 1

        result = remove_batch(state, batch_id)
        assert result is True
        assert len(state["batches"]) == 0


class TestItemOperations:
    """Tests for item queries and updates"""

    def setup_method(self):
        setup_test_dir()
        self.state = load_state()

        # Add test batch with items
        batch = {
            "source": {"type": "manual"},
            "lines": [
                {"canonical": "chicken_breast", "name": "Chicken Breast",
                 "status": "active", "expiryDate": (date.today() + timedelta(days=2)).isoformat()},
                {"canonical": "spinach", "name": "Spinach",
                 "status": "active", "expiryDate": (date.today() + timedelta(days=3)).isoformat()},
                {"canonical": "milk", "name": "Milk",
                 "status": "consumed"},
            ]
        }
        add_batch(self.state, batch)

    def teardown_method(self):
        teardown_test_dir()

    def test_get_all_items_active_only(self):
        items = get_all_items(self.state, include_inactive=False)
        assert len(items) == 2  # Only active items

    def test_get_all_items_include_inactive(self):
        items = get_all_items(self.state, include_inactive=True)
        assert len(items) == 3  # All items

    def test_find_items_by_canonical(self):
        items = find_items_by_canonical(self.state, "chicken_breast")
        assert len(items) == 1
        assert items[0]["canonical"] == "chicken_breast"

    def test_update_item_status(self):
        items = find_items_by_canonical(self.state, "spinach")
        item_id = items[0]["id"]

        result = update_item_status(self.state, item_id, "consumed")
        assert result is True

        # Verify update
        items = find_items_by_canonical(self.state, "spinach", active_only=False)
        assert items[0]["status"] == "consumed"

    def test_mark_item_used(self):
        result = mark_item_used(self.state, "chicken_breast")
        assert result is True

        items = find_items_by_canonical(self.state, "chicken_breast", active_only=False)
        assert items[0]["status"] == "consumed"

    def test_mark_item_trashed(self):
        result = mark_item_trashed(self.state, "spinach")
        assert result is True

        items = find_items_by_canonical(self.state, "spinach", active_only=False)
        assert items[0]["status"] == "trashed"


class TestUndoOperations:
    """Tests for undo functionality"""

    def setup_method(self):
        setup_test_dir()

    def teardown_method(self):
        teardown_test_dir()

    def test_undo_last_add(self):
        state = load_state()

        batch = {
            "source": {"type": "manual"},
            "lines": [{"canonical": "eggs", "name": "Eggs", "status": "active"}]
        }
        add_batch(state, batch)
        assert len(state["batches"]) == 1

        undone = undo_last_add(state)
        assert undone is not None
        assert len(state["batches"]) == 0

    def test_undo_empty_stack(self):
        state = load_state()
        result = undo_last_add(state)
        assert result is None


class TestUserPreferences:
    """Tests for user preferences"""

    def setup_method(self):
        setup_test_dir()

    def teardown_method(self):
        teardown_test_dir()

    def test_get_default_prefs(self):
        state = load_state()
        prefs = get_user_prefs(state)

        assert "timezone" in prefs
        assert "reminderMode" in prefs

    def test_set_user_pref(self):
        state = load_state()
        set_user_pref(state, "diet", "vegetarian")

        prefs = get_user_prefs(state)
        assert prefs["diet"] == "vegetarian"


class TestShelfLife:
    """Tests for shelf life calculations"""

    def test_get_shelf_life_chicken(self):
        days = get_shelf_life_days("chicken_breast", "fridge")
        assert days == 2  # Chicken is very perishable

    def test_get_shelf_life_eggs(self):
        days = get_shelf_life_days("eggs", "fridge")
        assert days == 28  # Eggs last longer

    def test_get_shelf_life_frozen(self):
        days = get_shelf_life_days("chicken_breast", "freezer")
        assert days >= 90  # Frozen items last much longer

    def test_is_multi_use_item(self):
        assert is_multi_use_item("soy_sauce") is True
        assert is_multi_use_item("olive_oil") is True
        assert is_multi_use_item("chicken_breast") is False


def run_tests():
    """Run all tests"""
    import traceback

    test_classes = [
        TestStateManagement,
        TestBatchOperations,
        TestItemOperations,
        TestUndoOperations,
        TestUserPreferences,
        TestShelfLife,
    ]

    passed = 0
    failed = 0

    for test_class in test_classes:
        for method_name in dir(test_class):
            if method_name.startswith('test_'):
                instance = test_class()
                try:
                    if hasattr(instance, 'setup_method'):
                        instance.setup_method()

                    getattr(instance, method_name)()
                    print(f"  PASS: {test_class.__name__}.{method_name}")
                    passed += 1

                except AssertionError as e:
                    print(f"  FAIL: {test_class.__name__}.{method_name}")
                    print(f"        {e}")
                    failed += 1
                except Exception as e:
                    print(f"  ERROR: {test_class.__name__}.{method_name}")
                    print(f"         {e}")
                    traceback.print_exc()
                    failed += 1
                finally:
                    if hasattr(instance, 'teardown_method'):
                        try:
                            instance.teardown_method()
                        except Exception:
                            pass

    print()
    print(f"Results: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == '__main__':
    success = run_tests()
    sys.exit(0 if success else 1)
