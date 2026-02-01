#!/usr/bin/env python3
"""
Tests for extractor module
"""

import sys
from pathlib import Path
from datetime import date, timedelta

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts'))

from extractor import (
    parse_manual_item, extract_from_text,
    parse_correction, parse_date_string,
    parse_extraction_response, enrich_extraction, dedupe_items
)


class TestParseManualItem:
    """Tests for parsing individual manual items"""

    def test_simple_item(self):
        item = parse_manual_item("chicken breast")
        assert item is not None
        assert item["canonical"] == "chicken_breast"
        assert item["name"] == "Chicken Breast"

    def test_item_with_quantity(self):
        item = parse_manual_item("2 eggs")
        assert item is not None
        assert item["qty"] == 2
        assert item["canonical"] == "eggs"

    def test_item_with_quantity_and_unit(self):
        item = parse_manual_item("2 lbs chicken")
        assert item is not None
        assert item["qty"] == 2
        assert item["unit"] == "lbs"
        assert "chicken" in item["canonical"]

    def test_item_with_bags(self):
        item = parse_manual_item("3 bags of spinach")
        assert item is not None
        assert item["qty"] == 3
        assert item["unit"] == "bags"
        assert item["canonical"] == "spinach"

    def test_item_with_a_article(self):
        item = parse_manual_item("a chicken breast")
        assert item is not None
        assert item["qty"] == 1

    def test_dozen_quantity(self):
        item = parse_manual_item("dozen eggs")
        assert item is not None
        assert item["qty"] == 12

    def test_empty_item(self):
        item = parse_manual_item("")
        assert item is None

    def test_item_category_assigned(self):
        item = parse_manual_item("salmon")
        assert item["category"] == "meat"

        item = parse_manual_item("spinach")
        assert item["category"] == "produce"

        item = parse_manual_item("milk")
        assert item["category"] == "dairy"

    def test_storage_hint_assigned(self):
        item = parse_manual_item("chicken breast")
        assert item["storage_hint"] == "fridge"

        item = parse_manual_item("pasta")
        assert item["storage_hint"] == "pantry"


class TestExtractFromText:
    """Tests for extracting items from text"""

    def test_comma_separated(self):
        result = extract_from_text("chicken, spinach, eggs")
        assert len(result["items"]) == 3

    def test_semicolon_separated(self):
        result = extract_from_text("chicken; spinach; eggs")
        assert len(result["items"]) == 3

    def test_and_separated(self):
        result = extract_from_text("chicken and spinach and eggs")
        assert len(result["items"]) == 3

    def test_mixed_separators(self):
        result = extract_from_text("chicken, spinach and eggs")
        assert len(result["items"]) == 3

    def test_with_quantities(self):
        result = extract_from_text("2 lbs chicken, 1 bag spinach")
        assert len(result["items"]) == 2
        assert result["items"][0]["qty"] == 2


class TestParseCorrection:
    """Tests for parsing user corrections"""

    def test_quantity_correction(self):
        items = [{"canonical": "spinach", "name": "Spinach", "qty": 1}]
        updated, messages = parse_correction("spinach is 2 bags", items)

        assert updated[0]["qty"] == 2
        assert updated[0]["unit"] == "bags"
        assert len(messages) > 0

    def test_rename_correction(self):
        items = [{"canonical": "chicken_breast", "name": "Chicken Breast"}]
        # Format is "X not Y" meaning "X, not Y" (keep X, remove/change Y concept)
        # Or "change X to Y"
        updated, messages = parse_correction("change chicken to turkey", items)

        # Should have renamed away from chicken_breast
        assert updated[0]["canonical"] != "chicken_breast"
        assert len(messages) > 0

    def test_remove_correction(self):
        items = [
            {"canonical": "eggs", "name": "Eggs"},
            {"canonical": "milk", "name": "Milk"}
        ]
        updated, messages = parse_correction("remove eggs", items)

        assert len(updated) == 1
        assert updated[0]["canonical"] == "milk"

    def test_add_correction(self):
        items = [{"canonical": "eggs", "name": "Eggs"}]
        updated, messages = parse_correction("add butter", items)

        assert len(updated) == 2
        butter = [i for i in updated if "butter" in i["canonical"]]
        assert len(butter) == 1

    def test_set_expiry_correction(self):
        items = [{"canonical": "milk", "name": "Milk", "expiryDate": "2026-02-05"}]
        updated, messages = parse_correction("set milk expiry Feb 10", items)

        assert "2026-02-10" in updated[0]["expiryDate"]


class TestParseDateString:
    """Tests for date string parsing"""

    def test_month_day_format(self):
        result = parse_date_string("Feb 10")
        assert result is not None
        assert result.month == 2
        assert result.day == 10

    def test_full_month_format(self):
        result = parse_date_string("February 10")
        assert result is not None
        assert result.month == 2
        assert result.day == 10

    def test_slash_format(self):
        result = parse_date_string("2/10")
        assert result is not None
        assert result.month == 2
        assert result.day == 10

    def test_iso_format(self):
        result = parse_date_string("2026-02-10")
        assert result is not None
        assert result.year == 2026
        assert result.month == 2
        assert result.day == 10

    def test_relative_tomorrow(self):
        result = parse_date_string("tomorrow")
        expected = date.today() + timedelta(days=1)
        assert result == expected

    def test_relative_in_days(self):
        result = parse_date_string("in 5 days")
        expected = date.today() + timedelta(days=5)
        assert result == expected

    def test_invalid_date(self):
        result = parse_date_string("not a date")
        assert result is None


class TestDedupeItems:
    """Tests for item deduplication"""

    def test_combine_same_items(self):
        items = [
            {"canonical": "eggs", "purchaseDate": "2026-02-01", "qty": 1},
            {"canonical": "eggs", "purchaseDate": "2026-02-01", "qty": 2},
        ]
        result = dedupe_items(items)

        assert len(result) == 1
        assert result[0]["qty"] == 3

    def test_keep_different_dates(self):
        items = [
            {"canonical": "eggs", "purchaseDate": "2026-02-01", "qty": 1},
            {"canonical": "eggs", "purchaseDate": "2026-02-02", "qty": 1},
        ]
        result = dedupe_items(items)

        assert len(result) == 2

    def test_keep_different_items(self):
        items = [
            {"canonical": "eggs", "purchaseDate": "2026-02-01", "qty": 1},
            {"canonical": "milk", "purchaseDate": "2026-02-01", "qty": 1},
        ]
        result = dedupe_items(items)

        assert len(result) == 2


class TestParseExtractionResponse:
    """Tests for parsing LLM extraction responses"""

    def test_valid_json(self):
        response = '{"items": [{"name": "Chicken"}], "notes": []}'
        result = parse_extraction_response(response)

        assert "items" in result
        assert len(result["items"]) == 1

    def test_json_with_markdown(self):
        response = '```json\n{"items": [{"name": "Chicken"}]}\n```'
        result = parse_extraction_response(response)

        assert "items" in result

    def test_invalid_json(self):
        response = "not valid json at all"
        result = parse_extraction_response(response)

        assert "items" in result  # Should have empty items
        assert "error" in result

    def test_missing_items_key(self):
        response = '{"something": "else"}'
        result = parse_extraction_response(response)

        assert "items" in result
        assert len(result["items"]) == 0


def run_tests():
    """Run all tests"""
    import traceback

    test_classes = [
        TestParseManualItem,
        TestExtractFromText,
        TestParseCorrection,
        TestParseDateString,
        TestDedupeItems,
        TestParseExtractionResponse,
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
