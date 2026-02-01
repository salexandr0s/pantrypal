#!/usr/bin/env python3
"""
Item name canonicalization and categorization for Pantry Pal
Handles standardization, synonym mapping, and category inference
"""

import re
from typing import Optional

try:
    from config import (
        CATEGORY_PRODUCE, CATEGORY_MEAT, CATEGORY_DAIRY,
        CATEGORY_PANTRY, CATEGORY_FROZEN, CATEGORY_OTHER,
        STORAGE_FRIDGE, STORAGE_FREEZER, STORAGE_PANTRY, STORAGE_UNKNOWN
    )
except ImportError:
    CATEGORY_PRODUCE = "produce"
    CATEGORY_MEAT = "meat"
    CATEGORY_DAIRY = "dairy"
    CATEGORY_PANTRY = "pantry"
    CATEGORY_FROZEN = "frozen"
    CATEGORY_OTHER = "other"
    STORAGE_FRIDGE = "fridge"
    STORAGE_FREEZER = "freezer"
    STORAGE_PANTRY = "pantry"
    STORAGE_UNKNOWN = "unknown"


# ============================================================================
# Synonym Mappings
# ============================================================================

# Map various names to canonical forms
SYNONYMS = {
    # Proteins
    "chicken": "chicken_breast",
    "chicken breast": "chicken_breast",
    "chicken breasts": "chicken_breast",
    "boneless chicken": "chicken_breast",
    "skinless chicken": "chicken_breast",
    "chicken thigh": "chicken_thighs",
    "chicken thighs": "chicken_thighs",
    "chicken leg": "chicken_thighs",
    "chicken legs": "chicken_thighs",
    "chicken drumstick": "chicken_thighs",
    "chicken drumsticks": "chicken_thighs",
    "whole chicken": "whole_chicken",
    "rotisserie chicken": "cooked_chicken",

    "ground beef": "ground_beef",
    "minced beef": "ground_beef",
    "beef mince": "ground_beef",
    "hamburger meat": "ground_beef",
    "mince": "ground_beef",
    "mince meat": "ground_beef",

    "steak": "steak",
    "beef steak": "steak",
    "ribeye": "steak",
    "rib eye": "steak",
    "sirloin": "steak",
    "filet": "steak",
    "filet mignon": "steak",
    "new york strip": "steak",
    "strip steak": "steak",
    "t-bone": "steak",
    "t bone": "steak",

    "pork": "pork_chops",
    "pork chop": "pork_chops",
    "pork chops": "pork_chops",
    "pork loin": "pork_loin",
    "pork tenderloin": "pork_tenderloin",
    "ground pork": "ground_pork",
    "pork sausage": "sausage",
    "sausages": "sausage",
    "italian sausage": "sausage",

    "bacon": "bacon",
    "turkey bacon": "bacon",
    "ham": "ham",
    "deli ham": "ham",
    "prosciutto": "ham",

    "fish": "fish",
    "white fish": "fish",
    "cod": "fish",
    "tilapia": "fish",
    "halibut": "fish",
    "salmon": "salmon",
    "salmon fillet": "salmon",
    "salmon filet": "salmon",
    "smoked salmon": "smoked_salmon",
    "tuna": "tuna",
    "tuna steak": "tuna",
    "canned tuna": "canned_tuna",

    "shrimp": "shrimp",
    "prawns": "shrimp",
    "jumbo shrimp": "shrimp",
    "frozen shrimp": "shrimp",

    # Dairy
    "milk": "milk",
    "whole milk": "milk",
    "2% milk": "milk",
    "2 percent milk": "milk",
    "skim milk": "milk",
    "nonfat milk": "milk",
    "oat milk": "oat_milk",
    "almond milk": "almond_milk",
    "soy milk": "soy_milk",

    "eggs": "eggs",
    "egg": "eggs",
    "large eggs": "eggs",
    "dozen eggs": "eggs",
    "free range eggs": "eggs",
    "organic eggs": "eggs",

    "butter": "butter",
    "unsalted butter": "butter",
    "salted butter": "butter",

    "cheese": "cheese",
    "cheddar": "cheddar_cheese",
    "cheddar cheese": "cheddar_cheese",
    "sharp cheddar": "cheddar_cheese",
    "mozzarella": "mozzarella",
    "mozzarella cheese": "mozzarella",
    "parmesan": "parmesan",
    "parmigiano": "parmesan",
    "swiss cheese": "swiss_cheese",
    "feta": "feta_cheese",
    "feta cheese": "feta_cheese",
    "cream cheese": "cream_cheese",
    "goat cheese": "goat_cheese",
    "brie": "brie",
    "shredded cheese": "shredded_cheese",

    "yogurt": "yogurt",
    "greek yogurt": "greek_yogurt",
    "plain yogurt": "yogurt",

    "sour cream": "sour_cream",
    "heavy cream": "heavy_cream",
    "whipping cream": "heavy_cream",
    "half and half": "half_and_half",

    # Produce - Vegetables
    "spinach": "spinach",
    "baby spinach": "spinach",
    "fresh spinach": "spinach",

    "lettuce": "lettuce",
    "romaine": "romaine_lettuce",
    "romaine lettuce": "romaine_lettuce",
    "iceberg": "lettuce",
    "iceberg lettuce": "lettuce",
    "mixed greens": "mixed_greens",
    "salad mix": "mixed_greens",
    "spring mix": "mixed_greens",
    "arugula": "arugula",

    "kale": "kale",
    "swiss chard": "swiss_chard",
    "collard greens": "collard_greens",

    "broccoli": "broccoli",
    "broccoli florets": "broccoli",
    "cauliflower": "cauliflower",
    "brussels sprouts": "brussels_sprouts",
    "brussels": "brussels_sprouts",
    "cabbage": "cabbage",
    "red cabbage": "cabbage",

    "carrots": "carrots",
    "carrot": "carrots",
    "baby carrots": "carrots",

    "celery": "celery",
    "celery sticks": "celery",

    "tomato": "tomatoes",
    "tomatoes": "tomatoes",
    "cherry tomatoes": "cherry_tomatoes",
    "grape tomatoes": "cherry_tomatoes",
    "roma tomatoes": "tomatoes",
    "plum tomatoes": "tomatoes",

    "onion": "onions",
    "onions": "onions",
    "yellow onion": "onions",
    "white onion": "onions",
    "red onion": "red_onion",
    "green onion": "green_onions",
    "green onions": "green_onions",
    "scallion": "green_onions",
    "scallions": "green_onions",
    "shallot": "shallots",
    "shallots": "shallots",

    "garlic": "garlic",
    "garlic cloves": "garlic",
    "minced garlic": "garlic",

    "potato": "potatoes",
    "potatoes": "potatoes",
    "russet potato": "potatoes",
    "russet potatoes": "potatoes",
    "red potato": "potatoes",
    "red potatoes": "potatoes",
    "yukon gold": "potatoes",
    "sweet potato": "sweet_potato",
    "sweet potatoes": "sweet_potato",
    "yam": "sweet_potato",
    "yams": "sweet_potato",

    "bell pepper": "bell_peppers",
    "bell peppers": "bell_peppers",
    "red pepper": "bell_peppers",
    "green pepper": "bell_peppers",
    "yellow pepper": "bell_peppers",
    "pepper": "bell_peppers",
    "peppers": "bell_peppers",
    "jalapeno": "jalapeno",
    "jalapenos": "jalapeno",

    "mushroom": "mushrooms",
    "mushrooms": "mushrooms",
    "white mushrooms": "mushrooms",
    "button mushrooms": "mushrooms",
    "cremini": "mushrooms",
    "portobello": "portobello_mushrooms",

    "cucumber": "cucumber",
    "cucumbers": "cucumber",

    "zucchini": "zucchini",
    "squash": "squash",
    "yellow squash": "squash",
    "butternut squash": "butternut_squash",
    "acorn squash": "acorn_squash",

    "asparagus": "asparagus",
    "green beans": "green_beans",
    "string beans": "green_beans",
    "snap peas": "snap_peas",
    "snow peas": "snow_peas",
    "peas": "peas",
    "frozen peas": "frozen_peas",

    "corn": "corn",
    "corn on the cob": "corn",
    "frozen corn": "frozen_corn",
    "canned corn": "canned_corn",

    "avocado": "avocado",
    "avocados": "avocado",

    "eggplant": "eggplant",
    "artichoke": "artichoke",

    "ginger": "ginger",
    "fresh ginger": "ginger",

    "cilantro": "cilantro",
    "parsley": "parsley",
    "basil": "fresh_basil",
    "fresh basil": "fresh_basil",
    "mint": "mint",
    "dill": "dill",
    "rosemary": "fresh_rosemary",
    "fresh rosemary": "fresh_rosemary",
    "thyme": "fresh_thyme",
    "fresh thyme": "fresh_thyme",

    # Produce - Fruits
    "banana": "bananas",
    "bananas": "bananas",

    "apple": "apples",
    "apples": "apples",
    "red apple": "apples",
    "green apple": "apples",
    "granny smith": "apples",
    "fuji apple": "apples",
    "honeycrisp": "apples",

    "orange": "oranges",
    "oranges": "oranges",
    "navel orange": "oranges",

    "lemon": "lemons",
    "lemons": "lemons",
    "lime": "limes",
    "limes": "limes",

    "berries": "berries",
    "strawberry": "strawberries",
    "strawberries": "strawberries",
    "blueberry": "blueberries",
    "blueberries": "blueberries",
    "raspberry": "raspberries",
    "raspberries": "raspberries",
    "blackberry": "blackberries",
    "blackberries": "blackberries",

    "grape": "grapes",
    "grapes": "grapes",
    "red grapes": "grapes",
    "green grapes": "grapes",

    "melon": "melon",
    "cantaloupe": "cantaloupe",
    "honeydew": "honeydew",
    "watermelon": "watermelon",

    "pear": "pears",
    "pears": "pears",

    "peach": "peaches",
    "peaches": "peaches",

    "plum": "plums",
    "plums": "plums",

    "mango": "mango",
    "mangos": "mango",
    "mangoes": "mango",

    "pineapple": "pineapple",

    "kiwi": "kiwi",
    "kiwis": "kiwi",

    # Pantry - Grains/Bread
    "bread": "bread",
    "white bread": "bread",
    "wheat bread": "wheat_bread",
    "whole wheat bread": "wheat_bread",
    "sourdough": "sourdough_bread",
    "baguette": "baguette",
    "rolls": "dinner_rolls",
    "hamburger buns": "hamburger_buns",
    "hot dog buns": "hot_dog_buns",

    "tortilla": "tortillas",
    "tortillas": "tortillas",
    "flour tortillas": "flour_tortillas",
    "corn tortillas": "corn_tortillas",

    "pasta": "pasta",
    "spaghetti": "spaghetti",
    "penne": "penne",
    "linguine": "linguine",
    "fettuccine": "fettuccine",
    "macaroni": "macaroni",
    "noodles": "noodles",
    "egg noodles": "egg_noodles",

    "rice": "rice",
    "white rice": "white_rice",
    "brown rice": "brown_rice",
    "jasmine rice": "jasmine_rice",
    "basmati rice": "basmati_rice",

    "oats": "oats",
    "oatmeal": "oats",
    "rolled oats": "oats",
    "steel cut oats": "steel_cut_oats",

    "cereal": "cereal",
    "granola": "granola",

    "quinoa": "quinoa",
    "couscous": "couscous",

    # Pantry - Canned/Jarred
    "canned tomatoes": "canned_tomatoes",
    "diced tomatoes": "canned_tomatoes",
    "crushed tomatoes": "canned_tomatoes",
    "tomato sauce": "tomato_sauce",
    "tomato paste": "tomato_paste",

    "canned beans": "canned_beans",
    "black beans": "black_beans",
    "kidney beans": "kidney_beans",
    "pinto beans": "pinto_beans",
    "chickpeas": "chickpeas",
    "garbanzo beans": "chickpeas",

    "peanut butter": "peanut_butter",
    "almond butter": "almond_butter",

    "jam": "jam",
    "jelly": "jam",
    "preserves": "jam",

    "coconut milk": "coconut_milk",
    "canned coconut milk": "coconut_milk",

    # Pantry - Oils/Vinegars
    "olive oil": "olive_oil",
    "extra virgin olive oil": "olive_oil",
    "vegetable oil": "vegetable_oil",
    "canola oil": "canola_oil",
    "coconut oil": "coconut_oil",
    "sesame oil": "sesame_oil",

    "vinegar": "vinegar",
    "white vinegar": "white_vinegar",
    "apple cider vinegar": "apple_cider_vinegar",
    "balsamic vinegar": "balsamic_vinegar",
    "rice vinegar": "rice_vinegar",

    # Pantry - Condiments
    "soy sauce": "soy_sauce",
    "fish sauce": "fish_sauce",
    "worcestershire": "worcestershire_sauce",
    "worcestershire sauce": "worcestershire_sauce",
    "hot sauce": "hot_sauce",
    "sriracha": "sriracha",
    "tabasco": "hot_sauce",

    "ketchup": "ketchup",
    "mustard": "mustard",
    "yellow mustard": "mustard",
    "dijon mustard": "dijon_mustard",

    "mayonnaise": "mayonnaise",
    "mayo": "mayonnaise",

    "bbq sauce": "bbq_sauce",
    "barbecue sauce": "bbq_sauce",

    "salad dressing": "salad_dressing",
    "ranch": "ranch_dressing",
    "ranch dressing": "ranch_dressing",

    # Pantry - Baking
    "flour": "flour",
    "all purpose flour": "flour",
    "bread flour": "bread_flour",
    "whole wheat flour": "whole_wheat_flour",

    "sugar": "sugar",
    "white sugar": "sugar",
    "brown sugar": "brown_sugar",
    "powdered sugar": "powdered_sugar",

    "baking soda": "baking_soda",
    "baking powder": "baking_powder",

    "vanilla": "vanilla_extract",
    "vanilla extract": "vanilla_extract",

    "chocolate chips": "chocolate_chips",
    "cocoa powder": "cocoa_powder",

    "honey": "honey",
    "maple syrup": "maple_syrup",

    "yeast": "yeast",
    "active dry yeast": "yeast",

    # Pantry - Spices
    "salt": "salt",
    "sea salt": "salt",
    "kosher salt": "salt",

    "pepper": "black_pepper",
    "black pepper": "black_pepper",
    "ground pepper": "black_pepper",

    "paprika": "paprika",
    "smoked paprika": "smoked_paprika",

    "cumin": "cumin",
    "ground cumin": "cumin",

    "oregano": "oregano",
    "dried oregano": "oregano",

    "basil": "dried_basil",
    "dried basil": "dried_basil",

    "thyme": "dried_thyme",
    "dried thyme": "dried_thyme",

    "rosemary": "dried_rosemary",
    "dried rosemary": "dried_rosemary",

    "cinnamon": "cinnamon",
    "ground cinnamon": "cinnamon",

    "nutmeg": "nutmeg",
    "ginger": "ground_ginger",
    "ground ginger": "ground_ginger",

    "chili powder": "chili_powder",
    "cayenne": "cayenne_pepper",
    "cayenne pepper": "cayenne_pepper",
    "red pepper flakes": "red_pepper_flakes",

    "curry powder": "curry_powder",
    "turmeric": "turmeric",

    "garlic powder": "garlic_powder",
    "onion powder": "onion_powder",

    "italian seasoning": "italian_seasoning",
    "taco seasoning": "taco_seasoning",

    # Frozen
    "frozen vegetables": "frozen_vegetables",
    "frozen fruit": "frozen_fruit",
    "frozen berries": "frozen_berries",
    "frozen pizza": "frozen_pizza",
    "ice cream": "ice_cream",
}


# ============================================================================
# Category Keywords
# ============================================================================

CATEGORY_KEYWORDS = {
    CATEGORY_MEAT: [
        "chicken", "beef", "pork", "lamb", "turkey", "duck",
        "steak", "bacon", "ham", "sausage", "meatball",
        "fish", "salmon", "tuna", "shrimp", "prawn", "cod", "tilapia",
        "ground", "mince", "fillet", "filet"
    ],
    CATEGORY_DAIRY: [
        "milk", "cheese", "yogurt", "butter", "cream", "egg",
        "cheddar", "mozzarella", "parmesan", "feta", "brie",
        "sour cream", "cottage cheese", "ricotta"
    ],
    CATEGORY_PRODUCE: [
        "apple", "banana", "orange", "lemon", "lime", "berry",
        "grape", "melon", "peach", "pear", "plum", "mango", "kiwi",
        "lettuce", "spinach", "kale", "broccoli", "carrot", "celery",
        "tomato", "onion", "garlic", "potato", "pepper", "cucumber",
        "mushroom", "avocado", "corn", "bean", "pea", "squash",
        "cilantro", "parsley", "basil", "mint", "dill"
    ],
    CATEGORY_FROZEN: [
        "frozen", "ice cream"
    ],
    CATEGORY_PANTRY: [
        "pasta", "rice", "bread", "flour", "sugar", "oil", "vinegar",
        "sauce", "can", "canned", "jar", "dried", "spice", "seasoning",
        "salt", "pepper", "cereal", "oat", "granola", "honey", "syrup",
        "peanut butter", "jam", "jelly", "tortilla", "chip", "cracker"
    ]
}

# Keywords that indicate specific storage
STORAGE_KEYWORDS = {
    STORAGE_FREEZER: ["frozen", "ice cream", "freezer"],
    STORAGE_FRIDGE: ["fresh", "raw", "deli"],
    STORAGE_PANTRY: ["canned", "dried", "dry", "jarred"]
}


# ============================================================================
# Canonicalization Functions
# ============================================================================

def canonicalize_name(name: str) -> str:
    """
    Convert item name to canonical form (lowercase_snake_case).

    Args:
        name: Raw item name

    Returns:
        Canonical name
    """
    if not name:
        return "unknown"

    # Lowercase and strip
    name = name.lower().strip()

    # Check synonyms first (before any transformation)
    if name in SYNONYMS:
        return SYNONYMS[name]

    # Remove common prefixes that don't affect identity
    prefixes_to_remove = [
        "fresh ", "organic ", "natural ", "free range ",
        "farm fresh ", "all natural ", "premium ", "select "
    ]
    for prefix in prefixes_to_remove:
        if name.startswith(prefix):
            name = name[len(prefix):]

    # Check synonyms again after prefix removal
    if name in SYNONYMS:
        return SYNONYMS[name]

    # Remove brand names (anything in parentheses)
    name = re.sub(r'\([^)]*\)', '', name)

    # Remove package info like "16 oz", "2 lb"
    name = re.sub(r'\b\d+\s*(oz|lb|lbs|kg|g|ml|l|gallon|gal)\b', '', name, flags=re.IGNORECASE)

    # Remove extra whitespace
    name = ' '.join(name.split())

    # Final synonym check
    if name in SYNONYMS:
        return SYNONYMS[name]

    # Convert to snake_case
    canonical = name.replace(' ', '_')
    canonical = re.sub(r'[^a-z0-9_]', '', canonical)
    canonical = re.sub(r'_+', '_', canonical)
    canonical = canonical.strip('_')

    return canonical or "unknown"


def categorize_item(canonical: str) -> str:
    """
    Determine category for an item based on its canonical name.

    Args:
        canonical: Canonical item name

    Returns:
        Category string
    """
    canonical_lower = canonical.lower()

    # Check each category's keywords
    for category, keywords in CATEGORY_KEYWORDS.items():
        for keyword in keywords:
            if keyword in canonical_lower:
                return category

    return CATEGORY_OTHER


def infer_storage(canonical: str, category: str = None) -> str:
    """
    Infer storage location for an item.

    Args:
        canonical: Canonical item name
        category: Item category (optional, will be inferred if not provided)

    Returns:
        Storage location
    """
    if category is None:
        category = categorize_item(canonical)

    canonical_lower = canonical.lower()

    # Check storage keywords first
    for storage, keywords in STORAGE_KEYWORDS.items():
        for keyword in keywords:
            if keyword in canonical_lower:
                return storage

    # Default storage by category
    category_storage = {
        CATEGORY_MEAT: STORAGE_FRIDGE,
        CATEGORY_DAIRY: STORAGE_FRIDGE,
        CATEGORY_PRODUCE: STORAGE_FRIDGE,
        CATEGORY_FROZEN: STORAGE_FREEZER,
        CATEGORY_PANTRY: STORAGE_PANTRY,
        CATEGORY_OTHER: STORAGE_FRIDGE
    }

    # Special cases within categories
    # Root vegetables can be stored in pantry
    root_veggies = ["potato", "onion", "garlic", "sweet_potato"]
    if category == CATEGORY_PRODUCE:
        for root in root_veggies:
            if root in canonical_lower:
                return STORAGE_PANTRY

    # Some produce goes in pantry
    pantry_produce = ["banana", "avocado", "tomato"]
    if category == CATEGORY_PRODUCE:
        for item in pantry_produce:
            if item in canonical_lower:
                return STORAGE_PANTRY

    return category_storage.get(category, STORAGE_FRIDGE)


def normalize_unit(unit: str) -> Optional[str]:
    """Normalize unit strings to standard forms"""
    if not unit:
        return None

    unit = unit.lower().strip()

    # Unit normalization map
    unit_map = {
        "lb": "lb",
        "lbs": "lb",
        "pound": "lb",
        "pounds": "lb",
        "oz": "oz",
        "ounce": "oz",
        "ounces": "oz",
        "kg": "kg",
        "kilogram": "kg",
        "kilograms": "kg",
        "g": "g",
        "gram": "g",
        "grams": "g",
        "gal": "gallon",
        "gallon": "gallon",
        "gallons": "gallon",
        "qt": "quart",
        "quart": "quart",
        "quarts": "quart",
        "pt": "pint",
        "pint": "pint",
        "pints": "pint",
        "l": "liter",
        "liter": "liter",
        "liters": "liter",
        "ml": "ml",
        "milliliter": "ml",
        "milliliters": "ml",
        "pack": "pack",
        "packs": "pack",
        "package": "pack",
        "packages": "pack",
        "pkg": "pack",
        "box": "box",
        "boxes": "box",
        "bag": "bag",
        "bags": "bag",
        "bunch": "bunch",
        "bunches": "bunch",
        "carton": "carton",
        "cartons": "carton",
        "can": "can",
        "cans": "can",
        "jar": "jar",
        "jars": "jar",
        "bottle": "bottle",
        "bottles": "bottle",
        "container": "container",
        "containers": "container",
        "dozen": "dozen",
        "doz": "dozen",
    }

    return unit_map.get(unit, unit)


def get_display_name(canonical: str) -> str:
    """
    Convert canonical name to display format.

    Args:
        canonical: Canonical item name (lowercase_snake_case)

    Returns:
        Display name (Title Case)
    """
    # Replace underscores with spaces and title case
    return ' '.join(word.capitalize() for word in canonical.split('_'))


def fuzzy_match(query: str, items: list, threshold: float = 0.6) -> list:
    """
    Find items that fuzzy match the query.

    Args:
        query: Search query
        items: List of items (dicts with 'canonical' and 'name' keys)
        threshold: Minimum similarity score (0-1)

    Returns:
        List of matching items
    """
    query_lower = query.lower()
    query_canonical = canonicalize_name(query)

    matches = []
    for item in items:
        canonical = item.get("canonical", "")
        name = item.get("name", "").lower()

        # Exact matches
        if query_canonical == canonical or query_lower == name:
            matches.append((item, 1.0))
            continue

        # Substring matches
        if query_lower in canonical or query_lower in name:
            matches.append((item, 0.9))
            continue

        if canonical in query_lower or name in query_lower:
            matches.append((item, 0.8))
            continue

        # Simple word overlap scoring
        query_words = set(query_lower.split())
        canonical_words = set(canonical.split('_'))
        name_words = set(name.split())

        overlap = len(query_words & (canonical_words | name_words))
        total = len(query_words)

        if total > 0:
            score = overlap / total
            if score >= threshold:
                matches.append((item, score))

    # Sort by score descending
    matches.sort(key=lambda x: x[1], reverse=True)

    return [m[0] for m in matches]
