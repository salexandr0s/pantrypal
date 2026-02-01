#!/usr/bin/env python3
"""
Configuration settings for Pantry Pal Skill
Centralized location for all configurable values
"""

from pathlib import Path

# Data storage location
DATA_DIR = Path.home() / '.config' / 'clawdbot-pantry'
PANTRY_STATE_FILE = DATA_DIR / 'pantry_state.json'
SHELF_LIFE_FILE = DATA_DIR / 'shelf_life.json'

# File permissions (owner read/write only)
FILE_PERMISSIONS = 0o600

# Schema version for migrations
SCHEMA_VERSION = 1

# Default user preferences
DEFAULT_TIMEZONE = "UTC"
DEFAULT_REMINDER_MODE = "daily"  # "daily", "critical", "off"
DEFAULT_EXPIRY_WARNING_DAYS = 2

# Expiration confidence levels
CONFIDENCE_HIGH = "high"
CONFIDENCE_MED = "med"
CONFIDENCE_LOW = "low"

# Item statuses
STATUS_ACTIVE = "active"
STATUS_PARTIAL = "partial"
STATUS_CONSUMED = "consumed"
STATUS_TRASHED = "trashed"
STATUS_FROZEN = "frozen"

# Storage locations
STORAGE_FRIDGE = "fridge"
STORAGE_FREEZER = "freezer"
STORAGE_PANTRY = "pantry"
STORAGE_UNKNOWN = "unknown"

# Food categories
CATEGORY_PRODUCE = "produce"
CATEGORY_MEAT = "meat"
CATEGORY_DAIRY = "dairy"
CATEGORY_PANTRY = "pantry"
CATEGORY_FROZEN = "frozen"
CATEGORY_OTHER = "other"

# Multi-use item settings
MULTI_USE_INITIAL_PROBABILITY = 0.95
MULTI_USE_DECAY_PER_DAY = 0.002
MULTI_USE_FLOOR = 0.2
MULTI_USE_THRESHOLD = 0.6  # Items above this threshold are "likely have"

# Reminder settings
REMINDER_CRITICAL_HOURS = 48
REMINDER_DAILY_HOURS = 72
SOFT_REMINDER_COOLDOWN_HOURS = 18

# OCR/Vision settings
EXTRACTION_RETRY_COUNT = 1
MIN_CONFIDENCE_FOR_AUTO_COMMIT = 0.85  # Disabled in v1, but here for future

# Recipe suggestion settings
DEFAULT_RECIPE_COUNT = 3
MAX_RECIPE_COUNT = 7
DEFAULT_MAX_MISSING_INGREDIENTS = 3
QUICK_MEAL_MINUTES = 30

# Freezer extension multipliers (how much longer items last when frozen)
FREEZER_EXTENSION = {
    "meat": 60,       # Fresh meat: ~2 days -> 60+ days frozen
    "poultry": 60,
    "fish": 45,
    "dairy": 30,      # Most dairy doesn't freeze well, conservative
    "produce": 30,    # Blanched vegetables
    "bread": 90,
    "default": 30
}

# Category to emoji mapping
CATEGORY_EMOJIS = {
    "produce": "\U0001F966",  # broccoli
    "meat": "\U0001F969",     # steak
    "dairy": "\U0001F95B",    # milk
    "pantry": "\U0001F96B",   # canned food
    "frozen": "\U0001F9CA",   # ice
    "other": "\U0001F4E6",    # package
}

# Storage to emoji mapping
STORAGE_EMOJIS = {
    "fridge": "\U0001F9CA",   # ice cube
    "freezer": "\u2744\ufe0f", # snowflake
    "pantry": "\U0001F3E0",   # house
    "unknown": "\u2753",      # question mark
}

# Status to emoji mapping
STATUS_EMOJIS = {
    "active": "\u2705",       # check mark
    "partial": "\U0001F7E1",  # yellow circle
    "consumed": "\U0001F37D\ufe0f",  # fork and knife
    "trashed": "\U0001F5D1\ufe0f",   # wastebasket
    "frozen": "\u2744\ufe0f",        # snowflake
}

# Common multi-use items (staples that last a long time)
KNOWN_MULTI_USE_ITEMS = [
    # Oils and vinegars
    "olive_oil", "vegetable_oil", "sesame_oil", "coconut_oil",
    "balsamic_vinegar", "rice_vinegar", "apple_cider_vinegar", "white_vinegar",

    # Sauces and condiments
    "soy_sauce", "fish_sauce", "worcestershire_sauce", "hot_sauce",
    "ketchup", "mustard", "mayonnaise", "sriracha",

    # Spices and seasonings
    "salt", "pepper", "garlic_powder", "onion_powder", "paprika",
    "cumin", "oregano", "basil", "thyme", "rosemary", "cinnamon",
    "chili_powder", "curry_powder", "turmeric", "ginger_powder",

    # Baking
    "flour", "sugar", "brown_sugar", "baking_soda", "baking_powder",
    "vanilla_extract", "honey", "maple_syrup",

    # Canned/jarred
    "peanut_butter", "jam", "tomato_paste", "coconut_milk",
]

# Default shelf life by category+storage (in days)
# These are conservative estimates - user can override
DEFAULT_SHELF_LIFE = {
    # Produce in fridge
    ("produce", "fridge"): 5,
    ("produce", "pantry"): 7,  # Root vegetables, onions
    ("produce", "freezer"): 180,

    # Meat in fridge/freezer
    ("meat", "fridge"): 2,
    ("meat", "freezer"): 120,

    # Dairy in fridge
    ("dairy", "fridge"): 7,
    ("dairy", "freezer"): 30,

    # Pantry items
    ("pantry", "pantry"): 365,
    ("pantry", "fridge"): 180,

    # Frozen items
    ("frozen", "freezer"): 180,

    # Default fallback
    ("other", "fridge"): 7,
    ("other", "freezer"): 90,
    ("other", "pantry"): 30,
}
