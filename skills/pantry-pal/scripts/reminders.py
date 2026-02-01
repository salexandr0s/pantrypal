#!/usr/bin/env python3
"""
Reminder system for Pantry Pal
Handles expiration alerts and soft reminders
"""

from datetime import datetime, date, timedelta
from typing import Dict, List, Optional

try:
    from config import (
        REMINDER_CRITICAL_HOURS, REMINDER_DAILY_HOURS,
        SOFT_REMINDER_COOLDOWN_HOURS, DEFAULT_EXPIRY_WARNING_DAYS,
        STATUS_ACTIVE, STATUS_PARTIAL, STATUS_FROZEN,
        STORAGE_EMOJIS
    )
    from storage import (
        get_all_items, get_user_prefs, set_user_pref
    )
    from canonicalizer import get_display_name
except ImportError:
    REMINDER_CRITICAL_HOURS = 48
    REMINDER_DAILY_HOURS = 72
    SOFT_REMINDER_COOLDOWN_HOURS = 18
    DEFAULT_EXPIRY_WARNING_DAYS = 2
    STATUS_ACTIVE = "active"
    STATUS_PARTIAL = "partial"
    STATUS_FROZEN = "frozen"
    STORAGE_EMOJIS = {}


# ============================================================================
# Expiring Items
# ============================================================================

def get_expiring_items(state: Dict, days: int = None) -> List[Dict]:
    """
    Get items expiring within N days.

    Args:
        state: Pantry state
        days: Days threshold (uses user pref or default if None)

    Returns:
        List of expiring items sorted by expiry date
    """
    if days is None:
        prefs = get_user_prefs(state)
        days = prefs.get("expiryWarningDays", DEFAULT_EXPIRY_WARNING_DAYS)

    items = get_all_items(state, include_inactive=False)
    today = date.today()
    cutoff = today + timedelta(days=days)

    expiring = []
    for item in items:
        expiry_str = item.get("expiryDate")
        if not expiry_str:
            continue

        try:
            expiry = datetime.fromisoformat(expiry_str).date()
            if expiry <= cutoff:
                item["daysUntilExpiry"] = (expiry - today).days
                expiring.append(item)
        except (ValueError, TypeError):
            continue

    # Sort by expiry date (soonest first)
    expiring.sort(key=lambda x: x.get("daysUntilExpiry", 999))

    return expiring


def get_expired_items(state: Dict) -> List[Dict]:
    """Get items that are already expired"""
    items = get_all_items(state, include_inactive=False)
    today = date.today()

    expired = []
    for item in items:
        expiry_str = item.get("expiryDate")
        if not expiry_str:
            continue

        try:
            expiry = datetime.fromisoformat(expiry_str).date()
            if expiry < today:
                item["daysExpired"] = (today - expiry).days
                expired.append(item)
        except (ValueError, TypeError):
            continue

    return expired


# ============================================================================
# Soft Reminders
# ============================================================================

def check_soft_reminder(state: Dict) -> Optional[str]:
    """
    Check if a soft reminder should be shown.

    Soft reminders trigger when:
    1. User messages and it's been > SOFT_REMINDER_COOLDOWN_HOURS since last reminder
    2. There are items expiring within the reminder threshold
    3. Reminder mode is not 'off'

    Returns:
        Reminder message string or None
    """
    prefs = get_user_prefs(state)
    reminder_mode = prefs.get("reminderMode", "daily")

    if reminder_mode == "off":
        return None

    # Check cooldown
    last_reminder = state.get("lastReminderAt")
    if last_reminder:
        try:
            last_time = datetime.fromisoformat(last_reminder)
            hours_since = (datetime.now() - last_time).total_seconds() / 3600

            if hours_since < SOFT_REMINDER_COOLDOWN_HOURS:
                return None
        except (ValueError, TypeError):
            pass

    # Determine threshold based on mode
    if reminder_mode == "critical":
        hours_threshold = REMINDER_CRITICAL_HOURS
    else:  # daily
        hours_threshold = REMINDER_DAILY_HOURS

    days_threshold = hours_threshold / 24

    # Get expiring items
    expiring = get_expiring_items(state, days=int(days_threshold))
    expired = get_expired_items(state)

    if not expiring and not expired:
        return None

    # Build reminder message
    message = _build_reminder_message(expiring, expired, reminder_mode)

    # Update last reminder time
    state["lastReminderAt"] = datetime.now().isoformat()

    return message


def _build_reminder_message(expiring: List[Dict], expired: List[Dict],
                            mode: str) -> str:
    """Build a reminder message for expiring/expired items"""
    lines = []

    # Warning emoji for urgency
    if expired or any(item.get("daysUntilExpiry", 99) <= 1 for item in expiring):
        lines.append("Pantry Alert!")
    else:
        lines.append("Pantry Reminder")

    lines.append("")

    # Expired items (most urgent)
    if expired:
        lines.append("EXPIRED:")
        for item in expired[:3]:  # Limit to 3
            name = item.get("name") or get_display_name(item.get("canonical", ""))
            days = item.get("daysExpired", 0)
            lines.append(f"  - {name} (expired {days}d ago)")
        if len(expired) > 3:
            lines.append(f"  ... and {len(expired) - 3} more")
        lines.append("")

    # Expiring soon
    if expiring:
        # Group by urgency
        today_items = [i for i in expiring if i.get("daysUntilExpiry", 99) == 0]
        tomorrow_items = [i for i in expiring if i.get("daysUntilExpiry", 99) == 1]
        soon_items = [i for i in expiring if 1 < i.get("daysUntilExpiry", 99) <= 3]

        if today_items:
            lines.append("Expires TODAY:")
            for item in today_items[:3]:
                name = item.get("name") or get_display_name(item.get("canonical", ""))
                lines.append(f"  - {name}")
            lines.append("")

        if tomorrow_items:
            lines.append("Expires tomorrow:")
            for item in tomorrow_items[:3]:
                name = item.get("name") or get_display_name(item.get("canonical", ""))
                lines.append(f"  - {name}")
            lines.append("")

        if soon_items and mode == "daily":
            lines.append("Expiring soon:")
            for item in soon_items[:3]:
                name = item.get("name") or get_display_name(item.get("canonical", ""))
                days = item.get("daysUntilExpiry", 0)
                lines.append(f"  - {name} ({days}d)")
            lines.append("")

    # Suggestions
    total_urgent = len(expired) + len([i for i in expiring if i.get("daysUntilExpiry", 99) <= 1])
    if total_urgent > 0:
        lines.append("Use '/pantry cook --waste' for recipe ideas!")

    return "\n".join(lines)


# ============================================================================
# Scheduled Reminders
# ============================================================================

def generate_daily_digest(state: Dict) -> Optional[str]:
    """
    Generate a daily digest for scheduled reminders.

    This would be called by clawdbot cron.
    """
    prefs = get_user_prefs(state)
    reminder_mode = prefs.get("reminderMode", "daily")

    if reminder_mode == "off":
        return None

    # Get items based on mode
    if reminder_mode == "critical":
        days = 2
    else:
        days = 3

    expiring = get_expiring_items(state, days=days)
    expired = get_expired_items(state)

    if not expiring and not expired:
        return None

    # Build digest
    lines = []
    lines.append("Daily Pantry Digest")
    lines.append("=" * 40)
    lines.append("")

    # Summary
    total_items = len(get_all_items(state, include_inactive=False))
    lines.append(f"Total items: {total_items}")
    lines.append(f"Expiring soon: {len(expiring)}")
    if expired:
        lines.append(f"Already expired: {len(expired)}")
    lines.append("")

    # Details
    if expired:
        lines.append("EXPIRED (consider discarding):")
        for item in expired:
            name = item.get("name") or get_display_name(item.get("canonical", ""))
            days = item.get("daysExpired", 0)
            lines.append(f"  {name} - {days} days ago")
        lines.append("")

    if expiring:
        lines.append("EXPIRING SOON:")
        for item in expiring:
            name = item.get("name") or get_display_name(item.get("canonical", ""))
            days = item.get("daysUntilExpiry", 0)

            if days == 0:
                urgency = "TODAY!"
            elif days == 1:
                urgency = "tomorrow"
            else:
                urgency = f"in {days} days"

            lines.append(f"  {name} - {urgency}")
        lines.append("")

    # Actions
    lines.append("Suggested actions:")
    if expired:
        lines.append("  - Check expired items and discard if spoiled")
    if expiring:
        lines.append("  - Cook a meal using expiring ingredients")
        lines.append("  - Freeze items to extend shelf life")

    lines.append("")
    lines.append("Commands:")
    lines.append("  /pantry cook --waste  - Recipes using expiring items")
    lines.append("  /pantry freeze <item> - Move to freezer")
    lines.append("  /pantry trash <item>  - Mark as discarded")

    return "\n".join(lines)


# ============================================================================
# Multi-Use Item Reminders
# ============================================================================

def get_staple_confirmation_needed(state: Dict) -> Optional[Dict]:
    """
    Check if any multi-use items need confirmation.

    Returns one item that should be confirmed, or None.
    Rate-limited to once per week per item.
    """
    from config import MULTI_USE_THRESHOLD

    index = state.get("itemsIndex", {})
    today = date.today()
    one_week_ago = today - timedelta(days=7)

    for canonical, data in index.items():
        if data.get("type") != "multi_use":
            continue

        prob = data.get("likelyHave", 0)

        # Only ask if probability is uncertain (0.3 - 0.7)
        if not (0.3 < prob < 0.7):
            continue

        # Check if we've asked recently
        last_confirmed = data.get("lastConfirmedAt")
        if last_confirmed:
            try:
                last_date = datetime.fromisoformat(last_confirmed).date()
                if last_date > one_week_ago:
                    continue
            except (ValueError, TypeError):
                pass

        # This item needs confirmation
        return {
            "canonical": canonical,
            "name": get_display_name(canonical),
            "probability": prob
        }

    return None


def format_staple_confirmation(item: Dict) -> str:
    """Format a staple confirmation question"""
    name = item.get("name", "this item")
    return f"Quick check: Do you still have {name}? (yes/no)"


# ============================================================================
# Utility Functions
# ============================================================================

def calculate_waste_score(state: Dict) -> Dict:
    """
    Calculate waste metrics for the pantry.

    Returns stats about expired/expiring items.
    """
    items = get_all_items(state, include_inactive=True)
    today = date.today()

    stats = {
        "total_items": 0,
        "active_items": 0,
        "expired_items": 0,
        "consumed_items": 0,
        "trashed_items": 0,
        "expiring_3_days": 0,
        "waste_rate": 0.0
    }

    for item in items:
        stats["total_items"] += 1
        status = item.get("status")

        if status in [STATUS_ACTIVE, STATUS_PARTIAL, STATUS_FROZEN]:
            stats["active_items"] += 1

            # Check if expiring soon
            expiry_str = item.get("expiryDate")
            if expiry_str:
                try:
                    expiry = datetime.fromisoformat(expiry_str).date()
                    if expiry < today:
                        stats["expired_items"] += 1
                    elif (expiry - today).days <= 3:
                        stats["expiring_3_days"] += 1
                except (ValueError, TypeError):
                    pass

        elif status == "consumed":
            stats["consumed_items"] += 1
        elif status == "trashed":
            stats["trashed_items"] += 1

    # Calculate waste rate
    total_resolved = stats["consumed_items"] + stats["trashed_items"]
    if total_resolved > 0:
        stats["waste_rate"] = stats["trashed_items"] / total_resolved

    return stats


def get_reminder_summary(state: Dict) -> str:
    """Get a quick summary for reminder display"""
    expiring = get_expiring_items(state, days=3)
    expired = get_expired_items(state)

    if not expiring and not expired:
        return "Pantry looking good!"

    parts = []
    if expired:
        parts.append(f"{len(expired)} expired")
    if expiring:
        parts.append(f"{len(expiring)} expiring soon")

    return ", ".join(parts)
