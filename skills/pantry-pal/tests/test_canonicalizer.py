#!/usr/bin/env python3
"""
Tests for canonicalizer module
"""

import sys
from pathlib import Path

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from canonicalizer import (
    canonicalize_name, categorize_item, infer_storage,
    normalize_unit, get_display_name, fuzzy_match
)


class TestCanonicalizeName:
    """Tests for canonicalize_name function"""

    def test_basic_lowercasing(self):
        assert canonicalize_name("Chicken Breast") == "chicken_breast"
        assert canonicalize_name("SPINACH") == "spinach"
        assert canonicalize_name("Mixed Case Item") == "mixed_case_item"

    def test_synonym_mapping(self):
        # Direct synonyms
        assert canonicalize_name("chicken") == "chicken_breast"
        assert canonicalize_name("ground beef") == "ground_beef"
        assert canonicalize_name("mince") == "ground_beef"

        # Variations
        assert canonicalize_name("2% milk") == "milk"
        assert canonicalize_name("large eggs") == "eggs"
        assert canonicalize_name("baby spinach") == "spinach"

    def test_prefix_removal(self):
        assert canonicalize_name("fresh spinach") == "spinach"
        assert canonicalize_name("organic eggs") == "eggs"
        assert canonicalize_name("free range chicken") == "chicken_breast"

    def test_package_info_removal(self):
        assert canonicalize_name("milk 16 oz") == "milk"
        assert canonicalize_name("chicken 2 lb") == "chicken_breast"

    def test_special_characters(self):
        # bell pepper maps to bell_peppers via synonym
        result = canonicalize_name("bell pepper!")
        assert "bell" in result and "pepper" in result
        assert canonicalize_name("chicken (organic)") == "chicken_breast"

    def test_empty_input(self):
        assert canonicalize_name("") == "unknown"
        assert canonicalize_name("   ") == "unknown"


class TestCategorizeItem:
    """Tests for categorize_item function"""

    def test_meat_category(self):
        assert categorize_item("chicken_breast") == "meat"
        assert categorize_item("ground_beef") == "meat"
        assert categorize_item("salmon") == "meat"
        assert categorize_item("shrimp") == "meat"

    def test_dairy_category(self):
        assert categorize_item("milk") == "dairy"
        assert categorize_item("eggs") == "dairy"
        assert categorize_item("cheddar_cheese") == "dairy"
        assert categorize_item("yogurt") == "dairy"

    def test_produce_category(self):
        assert categorize_item("spinach") == "produce"
        assert categorize_item("tomatoes") == "produce"
        assert categorize_item("bananas") == "produce"
        assert categorize_item("carrots") == "produce"

    def test_pantry_category(self):
        assert categorize_item("pasta") == "pantry"
        assert categorize_item("rice") == "pantry"
        assert categorize_item("olive_oil") == "pantry"
        assert categorize_item("flour") == "pantry"

    def test_frozen_category(self):
        # frozen items contain "frozen" or "ice cream" keywords
        assert categorize_item("frozen_vegetables") == "frozen"
        assert categorize_item("frozen_pizza") == "frozen"

    def test_unknown_items(self):
        assert categorize_item("unknown_item_xyz") == "other"


class TestInferStorage:
    """Tests for infer_storage function"""

    def test_meat_storage(self):
        assert infer_storage("chicken_breast", "meat") == "fridge"
        assert infer_storage("ground_beef", "meat") == "fridge"

    def test_frozen_storage(self):
        assert infer_storage("frozen_pizza", "frozen") == "freezer"
        assert infer_storage("ice_cream", "frozen") == "freezer"

    def test_pantry_storage(self):
        assert infer_storage("pasta", "pantry") == "pantry"
        assert infer_storage("rice", "pantry") == "pantry"
        assert infer_storage("canned_beans", "pantry") == "pantry"

    def test_produce_storage(self):
        # Most produce goes in fridge
        assert infer_storage("spinach", "produce") == "fridge"

        # Root vegetables can be in pantry
        assert infer_storage("potatoes", "produce") == "pantry"
        assert infer_storage("onions", "produce") == "pantry"


class TestNormalizeUnit:
    """Tests for normalize_unit function"""

    def test_weight_units(self):
        assert normalize_unit("lb") == "lb"
        assert normalize_unit("lbs") == "lb"
        assert normalize_unit("pound") == "lb"
        assert normalize_unit("pounds") == "lb"
        assert normalize_unit("oz") == "oz"
        assert normalize_unit("ounce") == "oz"

    def test_volume_units(self):
        assert normalize_unit("gal") == "gallon"
        assert normalize_unit("gallon") == "gallon"
        assert normalize_unit("gallons") == "gallon"

    def test_package_units(self):
        assert normalize_unit("pack") == "pack"
        assert normalize_unit("packs") == "pack"
        assert normalize_unit("package") == "pack"
        assert normalize_unit("bag") == "bag"
        assert normalize_unit("bags") == "bag"
        assert normalize_unit("dozen") == "dozen"

    def test_none_input(self):
        assert normalize_unit(None) is None
        assert normalize_unit("") is None


class TestGetDisplayName:
    """Tests for get_display_name function"""

    def test_basic_conversion(self):
        assert get_display_name("chicken_breast") == "Chicken Breast"
        assert get_display_name("spinach") == "Spinach"
        assert get_display_name("ground_beef") == "Ground Beef"

    def test_multiple_words(self):
        assert get_display_name("apple_cider_vinegar") == "Apple Cider Vinegar"


class TestFuzzyMatch:
    """Tests for fuzzy_match function"""

    def test_exact_match(self):
        items = [
            {"canonical": "chicken_breast", "name": "Chicken Breast"},
            {"canonical": "spinach", "name": "Spinach"},
        ]
        matches = fuzzy_match("chicken", items)
        assert len(matches) > 0
        assert matches[0]["canonical"] == "chicken_breast"

    def test_substring_match(self):
        items = [
            {"canonical": "chicken_breast", "name": "Chicken Breast"},
            {"canonical": "chicken_thighs", "name": "Chicken Thighs"},
        ]
        matches = fuzzy_match("chicken", items)
        assert len(matches) == 2

    def test_no_match(self):
        items = [
            {"canonical": "spinach", "name": "Spinach"},
        ]
        matches = fuzzy_match("xyz123", items)
        assert len(matches) == 0


def run_tests():
    """Run all tests"""
    import traceback

    test_classes = [
        TestCanonicalizeName,
        TestCategorizeItem,
        TestInferStorage,
        TestNormalizeUnit,
        TestGetDisplayName,
        TestFuzzyMatch,
    ]

    passed = 0
    failed = 0

    for test_class in test_classes:
        instance = test_class()
        for method_name in dir(instance):
            if method_name.startswith('test_'):
                try:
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

    print()
    print(f"Results: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == '__main__':
    success = run_tests()
    sys.exit(0 if success else 1)
