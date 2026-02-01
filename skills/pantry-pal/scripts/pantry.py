#!/usr/bin/env python3
"""
Pantry Pal Skill for Clawdbot
Main entry point with all pantry management commands
"""

import sys
import json
import argparse
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional

# Ensure local imports work
sys.path.insert(0, str(Path(__file__).parent))


def main():
    parser = argparse.ArgumentParser(
        description="Pantry Pal - Smart grocery and recipe assistant"
    )
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Add command
    add_parser = subparsers.add_parser('add', help='Add groceries to pantry')
    add_parser.add_argument('items', nargs='*', help='Items to add (or provide image path)')
    add_parser.add_argument('--image', '-i', help='Path to image of groceries/receipt')
    add_parser.add_argument('--confirm', '-y', action='store_true',
                           help='Skip confirmation prompt')

    # Show command
    show_parser = subparsers.add_parser('show', help='Show pantry contents')
    show_parser.add_argument('--all', '-a', action='store_true',
                            help='Include consumed/trashed items')
    show_parser.add_argument('--storage', '-s', choices=['fridge', 'freezer', 'pantry'],
                            help='Filter by storage location')
    show_parser.add_argument('--category', '-c',
                            choices=['produce', 'meat', 'dairy', 'pantry', 'frozen', 'other'],
                            help='Filter by category')

    # Expiring command
    expiring_parser = subparsers.add_parser('expiring', help='Show items expiring soon')
    expiring_parser.add_argument('days', nargs='?', type=int, default=2,
                                help='Days threshold (default: 2)')

    # Search command
    search_parser = subparsers.add_parser('search', help='Search for items')
    search_parser.add_argument('query', help='Search query')

    # Cook command (recipe suggestions)
    cook_parser = subparsers.add_parser('cook', help='Get recipe suggestions')
    cook_parser.add_argument('ingredients', nargs='*', help='Specific ingredients to use')
    cook_parser.add_argument('--quick', '-q', action='store_true',
                            help='Only quick recipes (under 30 min)')
    cook_parser.add_argument('--strict', '-s', action='store_true',
                            help='Only use pantry items (no shopping)')
    cook_parser.add_argument('--waste', '-w', action='store_true',
                            help='Prioritize expiring items')
    cook_parser.add_argument('--count', '-n', type=int, default=3,
                            help='Number of suggestions (default: 3)')

    # Use command (mark as consumed)
    use_parser = subparsers.add_parser('use', help='Mark item as used/consumed')
    use_parser.add_argument('item', help='Item name or ID')

    # Freeze command
    freeze_parser = subparsers.add_parser('freeze', help='Move item to freezer')
    freeze_parser.add_argument('item', help='Item name or ID')

    # Trash command
    trash_parser = subparsers.add_parser('trash', help='Mark item as spoiled/trashed')
    trash_parser.add_argument('item', help='Item name or ID')

    # Undo command
    undo_parser = subparsers.add_parser('undo', help='Undo last add')

    # Prefs command
    prefs_parser = subparsers.add_parser('prefs', help='Set preferences')
    prefs_parser.add_argument('--timezone', help='Set timezone (e.g., America/New_York)')
    prefs_parser.add_argument('--reminder', choices=['daily', 'critical', 'off'],
                             help='Set reminder mode')
    prefs_parser.add_argument('--diet', help='Set diet preference (e.g., vegetarian, vegan)')
    prefs_parser.add_argument('--allergies', help='Set allergies (comma-separated)')
    prefs_parser.add_argument('--dislikes', help='Set dislikes (comma-separated)')
    prefs_parser.add_argument('--cuisine', help='Set cuisine preferences (comma-separated)')
    prefs_parser.add_argument('--show', action='store_true', help='Show current preferences')

    # Reset command
    reset_parser = subparsers.add_parser('reset', help='Reset pantry data')
    reset_parser.add_argument('--all', action='store_true',
                             help='Also reset preferences')
    reset_parser.add_argument('--confirm', '-y', action='store_true',
                             help='Skip confirmation prompt')

    # Confirm command (for pending additions)
    confirm_parser = subparsers.add_parser('confirm', help='Confirm pending items')
    confirm_parser.add_argument('corrections', nargs='*',
                               help='Optional corrections before confirming')

    # Staples command
    staples_parser = subparsers.add_parser('staples', help='Manage staple items')
    staples_parser.add_argument('action', nargs='?', choices=['add', 'remove', 'list'],
                               default='list', help='Action to perform')
    staples_parser.add_argument('item', nargs='?', help='Item name')

    args = parser.parse_args()

    # Route to command handlers
    if args.command == 'add':
        return cmd_add(args.items, args.image, args.confirm)
    elif args.command == 'show':
        return cmd_show(args.all, args.storage, args.category)
    elif args.command == 'expiring':
        return cmd_expiring(args.days)
    elif args.command == 'search':
        return cmd_search(args.query)
    elif args.command == 'cook':
        return cmd_cook(args.ingredients, args.quick, args.strict, args.waste, args.count)
    elif args.command == 'use':
        return cmd_use(args.item)
    elif args.command == 'freeze':
        return cmd_freeze(args.item)
    elif args.command == 'trash':
        return cmd_trash(args.item)
    elif args.command == 'undo':
        return cmd_undo()
    elif args.command == 'prefs':
        return cmd_prefs(args)
    elif args.command == 'reset':
        return cmd_reset(args.all, args.confirm)
    elif args.command == 'confirm':
        return cmd_confirm(args.corrections)
    elif args.command == 'staples':
        return cmd_staples(args.action, args.item)
    else:
        parser.print_help()
        return 1


# ============================================================================
# Command Handlers
# ============================================================================

def cmd_add(items: List[str], image_path: Optional[str], auto_confirm: bool) -> int:
    """Add groceries to pantry"""
    try:
        from storage import load_state, save_state, add_batch, state_context
        from extractor import (
            extract_from_image, extract_from_text,
            enrich_extraction, dedupe_items
        )
        from reminders import check_soft_reminder

        # Check for soft reminder first
        with state_context() as state:
            reminder = check_soft_reminder(state)
            if reminder:
                print(reminder)
                print()

        # Determine input type
        if image_path:
            print(f"Analyzing image: {image_path}")
            extraction = extract_from_image(image_path)
        elif items:
            text = ' '.join(items)
            extraction = extract_from_text(text)
        else:
            print("Please provide items to add or an image path.")
            print("Examples:")
            print("  /pantry add chicken breast, spinach, eggs")
            print("  /pantry add --image /path/to/groceries.jpg")
            return 1

        # Check for errors
        if extraction.get("error"):
            print(f"Error: {extraction['error']}")
            return 1

        # Enrich with expiry dates
        extraction = enrich_extraction(extraction)
        items_list = extraction.get("items", [])

        if not items_list:
            print("No items found to add.")
            return 1

        # Deduplicate
        items_list = dedupe_items(items_list)

        # Display extracted items
        print()
        print("Found these items:")
        print()
        display_extracted_items(items_list)

        # Show notes/warnings
        if extraction.get("notes"):
            print()
            for note in extraction["notes"]:
                print(f"Note: {note}")

        if extraction.get("needs_user_confirmation"):
            print()
            print("Uncertain items:", ", ".join(extraction["needs_user_confirmation"]))

        # Confirmation
        if not auto_confirm:
            print()
            print('Reply "Confirm" to add, or make corrections like:')
            print('  - "spinach is 2 bags"')
            print('  - "set milk expiry Feb 10"')
            print('  - "remove eggs"')

            # Store pending items for later confirmation
            with state_context() as state:
                state["_pending"] = {
                    "items": items_list,
                    "extraction": extraction,
                    "timestamp": datetime.now().isoformat()
                }
            return 0

        # Auto-confirm: add immediately
        return _commit_items(items_list, extraction)

    except ImportError as e:
        print(f"Error: Required module not available: {e}")
        return 1
    except Exception as e:
        print(f"Error adding items: {e}")
        return 1


def cmd_confirm(corrections: List[str]) -> int:
    """Confirm pending items with optional corrections"""
    try:
        from storage import load_state, save_state, state_context
        from extractor import parse_correction, enrich_extraction

        with state_context() as state:
            pending = state.get("_pending")

            if not pending:
                print("No pending items to confirm.")
                return 1

            items = pending.get("items", [])
            extraction = pending.get("extraction", {})

            # Apply corrections if any
            if corrections:
                correction_text = ' '.join(corrections)
                items, messages = parse_correction(correction_text, items)

                for msg in messages:
                    print(msg)

                # Re-enrich after corrections
                extraction["items"] = items
                extraction = enrich_extraction(extraction)
                items = extraction.get("items", [])

            # Clear pending
            del state["_pending"]

        # Commit items
        return _commit_items(items, extraction)

    except Exception as e:
        print(f"Error confirming items: {e}")
        return 1


def _commit_items(items: List[Dict], extraction: Dict) -> int:
    """Commit items to pantry"""
    from storage import (
        state_context, add_batch, update_items_index
    )
    from storage import is_multi_use_item

    with state_context() as state:
        # Create batch
        batch = {
            "source": {
                "type": extraction.get("provider", "unknown"),
                "model": extraction.get("model", "unknown"),
                "confidence": _avg_confidence(items)
            },
            "lines": items
        }

        batch_id = add_batch(state, batch)

        # Update items index for multi-use items
        for item in items:
            if item.get("multiUse"):
                update_items_index(state, item["canonical"], is_multi_use=True)

    count = len(items)
    print()
    print(f"Added {count} item{'s' if count != 1 else ''} to your pantry.")
    return 0


def cmd_show(include_all: bool, storage_filter: str, category_filter: str) -> int:
    """Show pantry contents"""
    try:
        from storage import load_state, get_all_items
        from config import STORAGE_EMOJIS, CATEGORY_EMOJIS

        state = load_state()
        items = get_all_items(state, include_inactive=include_all)

        if not items:
            print("Your pantry is empty.")
            print("Use '/pantry add' to add groceries.")
            return 0

        # Apply filters
        if storage_filter:
            items = [i for i in items if i.get("storage") == storage_filter]
        if category_filter:
            items = [i for i in items if i.get("category") == category_filter]

        if not items:
            print("No items match your filters.")
            return 0

        # Group by storage
        by_storage = {}
        for item in items:
            storage = item.get("storage", "unknown")
            if storage not in by_storage:
                by_storage[storage] = []
            by_storage[storage].append(item)

        # Display
        print("Your Pantry")
        print("=" * 50)

        for storage in ["fridge", "freezer", "pantry", "unknown"]:
            if storage not in by_storage:
                continue

            emoji = STORAGE_EMOJIS.get(storage, "")
            print(f"\n{emoji} {storage.upper()}")
            print("-" * 30)

            # Sort by expiry date
            storage_items = sorted(
                by_storage[storage],
                key=lambda x: x.get("expiryDate", "9999")
            )

            for item in storage_items:
                display_item_line(item)

        print()
        print(f"Total: {len(items)} active items")
        return 0

    except Exception as e:
        print(f"Error showing pantry: {e}")
        return 1


def cmd_expiring(days: int) -> int:
    """Show items expiring within N days"""
    try:
        from storage import load_state, get_all_items
        from reminders import get_expiring_items

        state = load_state()
        expiring = get_expiring_items(state, days)

        if not expiring:
            print(f"No items expiring within {days} days.")
            return 0

        print(f"Items expiring within {days} days:")
        print("=" * 50)

        for item in expiring:
            display_item_line(item, show_urgency=True)

        print()
        print(f"Consider cooking or freezing these {len(expiring)} items.")
        return 0

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_search(query: str) -> int:
    """Search for items in pantry"""
    try:
        from storage import load_state, get_all_items
        from canonicalizer import fuzzy_match, canonicalize_name

        state = load_state()
        all_items = get_all_items(state, include_inactive=False)

        # Fuzzy search
        matches = fuzzy_match(query, all_items)

        # Also check multi-use items index
        index = state.get("itemsIndex", {})
        query_canonical = canonicalize_name(query)

        # Check if likely have multi-use item
        likely_have = None
        if query_canonical in index:
            prob = index[query_canonical].get("likelyHave", 0)
            if prob > 0.6:
                likely_have = (query_canonical, prob)

        if not matches and not likely_have:
            print(f"No items found matching '{query}'")
            return 0

        print(f"Search results for '{query}':")
        print("=" * 50)

        if matches:
            print("\nIn Pantry:")
            for item in matches[:10]:  # Limit results
                display_item_line(item)

        if likely_have:
            name, prob = likely_have
            pct = int(prob * 100)
            print(f"\nLikely have (staple): {name.replace('_', ' ').title()} ({pct}% confidence)")

        return 0

    except Exception as e:
        print(f"Error searching: {e}")
        return 1


def cmd_cook(ingredients: List[str], quick: bool, strict: bool,
             minimize_waste: bool, count: int) -> int:
    """Get recipe suggestions"""
    try:
        from recipes import generate_recipe_suggestions

        suggestions = generate_recipe_suggestions(
            specific_ingredients=ingredients,
            quick_only=quick,
            strict_mode=strict,
            minimize_waste=minimize_waste,
            count=count
        )

        if not suggestions:
            print("Could not generate recipe suggestions.")
            print("Make sure you have items in your pantry.")
            return 1

        print("Recipe Suggestions")
        print("=" * 50)

        for i, recipe in enumerate(suggestions, 1):
            print(f"\n{i}. {recipe['title']}")
            if recipe.get('reason'):
                print(f"   {recipe['reason']}")
            if recipe.get('time'):
                print(f"   Time: {recipe['time']}")
            if recipe.get('missing'):
                print(f"   Missing: {', '.join(recipe['missing'])}")

        print()
        print("Reply with a number for the full recipe!")
        return 0

    except Exception as e:
        print(f"Error generating recipes: {e}")
        return 1


def cmd_use(item: str) -> int:
    """Mark item as used/consumed"""
    try:
        from storage import state_context, mark_item_used
        from canonicalizer import canonicalize_name

        canonical = canonicalize_name(item)

        with state_context() as state:
            if mark_item_used(state, canonical):
                print(f"Marked {item} as used.")
                return 0
            else:
                print(f"Could not find '{item}' in your pantry.")
                return 1

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_freeze(item: str) -> int:
    """Move item to freezer"""
    try:
        from storage import state_context, freeze_item
        from canonicalizer import canonicalize_name

        canonical = canonicalize_name(item)

        with state_context() as state:
            if freeze_item(state, canonical):
                print(f"Moved {item} to freezer. Expiry extended.")
                return 0
            else:
                print(f"Could not find '{item}' in your pantry.")
                return 1

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_trash(item: str) -> int:
    """Mark item as trashed/spoiled"""
    try:
        from storage import state_context, mark_item_trashed
        from canonicalizer import canonicalize_name

        canonical = canonicalize_name(item)

        with state_context() as state:
            if mark_item_trashed(state, canonical):
                print(f"Removed {item} from pantry (marked as spoiled).")
                return 0
            else:
                print(f"Could not find '{item}' in your pantry.")
                return 1

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_undo() -> int:
    """Undo last batch add"""
    try:
        from storage import state_context, undo_last_add

        with state_context() as state:
            batch = undo_last_add(state)

            if batch:
                count = len(batch.get("lines", []))
                print(f"Undone: Removed {count} items from last add.")
                return 0
            else:
                print("Nothing to undo.")
                return 1

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_prefs(args) -> int:
    """Manage preferences"""
    try:
        from storage import state_context, get_user_prefs, set_user_pref

        with state_context() as state:
            prefs = get_user_prefs(state)

            if args.show or not any([args.timezone, args.reminder, args.diet,
                                     args.allergies, args.dislikes, args.cuisine]):
                # Show current preferences
                print("Current Preferences")
                print("=" * 40)
                print(f"Timezone: {prefs.get('timezone', 'UTC')}")
                print(f"Reminders: {prefs.get('reminderMode', 'daily')}")
                print(f"Diet: {prefs.get('diet') or 'None'}")
                print(f"Allergies: {', '.join(prefs.get('allergies', [])) or 'None'}")
                print(f"Dislikes: {', '.join(prefs.get('dislikes', [])) or 'None'}")
                print(f"Cuisine: {', '.join(prefs.get('cuisineBias', [])) or 'Any'}")
                return 0

            # Update preferences
            if args.timezone:
                set_user_pref(state, "timezone", args.timezone)
                print(f"Timezone set to: {args.timezone}")

            if args.reminder:
                set_user_pref(state, "reminderMode", args.reminder)
                print(f"Reminder mode set to: {args.reminder}")

            if args.diet:
                set_user_pref(state, "diet", args.diet if args.diet != "none" else None)
                print(f"Diet set to: {args.diet}")

            if args.allergies:
                allergies = [a.strip() for a in args.allergies.split(',')]
                set_user_pref(state, "allergies", allergies)
                print(f"Allergies set to: {', '.join(allergies)}")

            if args.dislikes:
                dislikes = [d.strip() for d in args.dislikes.split(',')]
                set_user_pref(state, "dislikes", dislikes)
                print(f"Dislikes set to: {', '.join(dislikes)}")

            if args.cuisine:
                cuisine = [c.strip() for c in args.cuisine.split(',')]
                set_user_pref(state, "cuisineBias", cuisine)
                print(f"Cuisine preferences set to: {', '.join(cuisine)}")

        return 0

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_reset(reset_all: bool, auto_confirm: bool) -> int:
    """Reset pantry data"""
    try:
        from storage import state_context, reset_pantry

        if not auto_confirm:
            msg = "all data including preferences" if reset_all else "pantry items"
            confirm = input(f"Reset {msg}? This cannot be undone. (yes/no): ")
            if confirm.lower() not in ('yes', 'y'):
                print("Cancelled.")
                return 0

        with state_context() as state:
            reset_pantry(state, keep_prefs=not reset_all)

        if reset_all:
            print("Pantry and preferences reset.")
        else:
            print("Pantry reset. Preferences kept.")

        return 0

    except Exception as e:
        print(f"Error: {e}")
        return 1


def cmd_staples(action: str, item: Optional[str]) -> int:
    """Manage staple items"""
    try:
        from storage import state_context, get_staples, set_staple
        from canonicalizer import canonicalize_name

        with state_context() as state:
            if action == 'list':
                staples = get_staples(state)
                enabled = [k for k, v in staples.items() if v]

                if not enabled:
                    print("No staples configured.")
                    print("Staples are items you always have (spices, oils, etc.)")
                    print("Use '/pantry staples add soy_sauce' to add one.")
                    return 0

                print("Staple Items")
                print("=" * 40)
                for staple in sorted(enabled):
                    print(f"  {staple.replace('_', ' ').title()}")
                return 0

            elif action == 'add':
                if not item:
                    print("Specify item to add as staple.")
                    return 1
                canonical = canonicalize_name(item)
                set_staple(state, canonical, True)
                print(f"Added {canonical.replace('_', ' ').title()} to staples.")
                return 0

            elif action == 'remove':
                if not item:
                    print("Specify item to remove from staples.")
                    return 1
                canonical = canonicalize_name(item)
                set_staple(state, canonical, False)
                print(f"Removed {canonical.replace('_', ' ').title()} from staples.")
                return 0

    except Exception as e:
        print(f"Error: {e}")
        return 1


# ============================================================================
# Display Helpers
# ============================================================================

def display_extracted_items(items: List[Dict]) -> None:
    """Display extracted items grouped by storage"""
    from config import STORAGE_EMOJIS

    by_storage = {}
    for item in items:
        storage = item.get("storage", "unknown")
        if storage not in by_storage:
            by_storage[storage] = []
        by_storage[storage].append(item)

    for storage in ["fridge", "freezer", "pantry", "unknown"]:
        if storage not in by_storage:
            continue

        emoji = STORAGE_EMOJIS.get(storage, "")
        print(f"{emoji} {storage.upper()}:")

        for item in by_storage[storage]:
            name = item.get("name", "Unknown")
            qty = item.get("qty")
            unit = item.get("unit")

            qty_str = ""
            if qty:
                qty_str = f"({qty}"
                if unit:
                    qty_str += f" {unit}"
                qty_str += ") "

            expiry = item.get("expiryDate", "")
            if expiry:
                try:
                    exp_date = datetime.fromisoformat(expiry).date()
                    expiry_str = f" - Expires ~{exp_date.strftime('%b %d')}"
                except ValueError:
                    expiry_str = ""
            else:
                expiry_str = ""

            multi_use = " (staple)" if item.get("multiUse") else ""

            print(f"  - {name} {qty_str}{expiry_str}{multi_use}")

        print()


def display_item_line(item: Dict, show_urgency: bool = False) -> None:
    """Display a single item line"""
    from config import STATUS_EMOJIS

    name = item.get("name") or item.get("canonical", "Unknown").replace('_', ' ').title()
    status = item.get("status", "active")
    status_emoji = STATUS_EMOJIS.get(status, "")

    qty = item.get("qty")
    unit = item.get("unit")
    qty_str = ""
    if qty:
        qty_str = f" ({qty}"
        if unit:
            qty_str += f" {unit}"
        qty_str += ")"

    expiry = item.get("expiryDate", "")
    expiry_str = ""
    urgency = ""

    if expiry:
        try:
            exp_date = datetime.fromisoformat(expiry).date()
            days_left = (exp_date - date.today()).days

            if days_left < 0:
                expiry_str = f" [EXPIRED {abs(days_left)}d ago]"
                urgency = " !!!"
            elif days_left == 0:
                expiry_str = " [Expires TODAY]"
                urgency = " !!"
            elif days_left <= 2:
                expiry_str = f" [Expires in {days_left}d]"
                urgency = " !"
            else:
                expiry_str = f" [~{exp_date.strftime('%b %d')}]"
        except ValueError:
            pass

    if show_urgency:
        print(f"  {status_emoji} {name}{qty_str}{expiry_str}{urgency}")
    else:
        print(f"  {status_emoji} {name}{qty_str}{expiry_str}")


def _avg_confidence(items: List[Dict]) -> str:
    """Calculate average confidence level"""
    if not items:
        return "low"

    total = sum(item.get("confidence", 0.5) for item in items)
    avg = total / len(items)

    if avg >= 0.8:
        return "high"
    elif avg >= 0.5:
        return "med"
    else:
        return "low"


if __name__ == '__main__':
    sys.exit(main())
