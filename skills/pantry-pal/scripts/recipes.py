#!/usr/bin/env python3
"""
Recipe suggestion generator for Pantry Pal
Uses LLM to generate recipes based on pantry contents
"""

import os
import json
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Any

try:
    import requests
except ImportError:
    requests = None

try:
    from config import (
        DEFAULT_RECIPE_COUNT, MAX_RECIPE_COUNT,
        DEFAULT_MAX_MISSING_INGREDIENTS, QUICK_MEAL_MINUTES,
        MULTI_USE_THRESHOLD
    )
    from storage import (
        load_state, get_all_items, get_user_prefs
    )
    from reminders import get_expiring_items
    from canonicalizer import get_display_name
except ImportError:
    DEFAULT_RECIPE_COUNT = 3
    MAX_RECIPE_COUNT = 7
    DEFAULT_MAX_MISSING_INGREDIENTS = 3
    QUICK_MEAL_MINUTES = 30
    MULTI_USE_THRESHOLD = 0.6


# ============================================================================
# Recipe Generation Prompt
# ============================================================================

RECIPE_PROMPT_TEMPLATE = """You are a helpful cooking assistant. Based on the available ingredients and preferences, suggest {count} recipe ideas.

AVAILABLE INGREDIENTS:
{ingredients}

{expiring_section}

USER PREFERENCES:
{preferences}

CONSTRAINTS:
{constraints}

For each recipe, provide:
1. title - A catchy recipe name
2. reason - Why this recipe is good (e.g., "Uses expiring chicken and spinach")
3. time - Estimated cooking time
4. missing - List of 0-3 common ingredients not in pantry (optional)
5. steps - 5-8 brief cooking steps
6. uses - Which pantry items this uses

Return ONLY valid JSON in this format:
{{
  "recipes": [
    {{
      "title": "Recipe Name",
      "reason": "Uses expiring items...",
      "time": "25 minutes",
      "missing": ["ingredient1"],
      "uses": ["chicken_breast", "spinach"],
      "steps": [
        "Step 1...",
        "Step 2..."
      ]
    }}
  ]
}}"""


# ============================================================================
# LLM Integration
# ============================================================================

def get_llm_config() -> Dict:
    """Get configuration for available LLM"""
    # Check for OpenAI
    if os.environ.get("OPENAI_API_KEY"):
        return {
            "provider": "openai",
            "api_key": os.environ.get("OPENAI_API_KEY"),
            "model": "gpt-4o-mini",  # Use cheaper model for recipes
            "endpoint": "https://api.openai.com/v1/chat/completions"
        }

    # Check for Gemini
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        return {
            "provider": "google",
            "api_key": api_key,
            "model": "gemini-1.5-flash",
            "endpoint": f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        }

    # Check for Anthropic
    if os.environ.get("ANTHROPIC_API_KEY"):
        return {
            "provider": "anthropic",
            "api_key": os.environ.get("ANTHROPIC_API_KEY"),
            "model": "claude-3-haiku-20240307",  # Use cheaper model
            "endpoint": "https://api.anthropic.com/v1/messages"
        }

    return {}


def call_llm(prompt: str, config: Dict) -> Optional[str]:
    """Call LLM with prompt and return response text"""
    if requests is None:
        return None

    provider = config.get("provider")

    try:
        if provider == "openai":
            headers = {
                "Authorization": f"Bearer {config['api_key']}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": config.get("model", "gpt-4o-mini"),
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 2000,
                "temperature": 0.7
            }
            response = requests.post(config["endpoint"], headers=headers,
                                     json=payload, timeout=60)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]

        elif provider == "google":
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.7,
                    "maxOutputTokens": 2000
                }
            }
            response = requests.post(config["endpoint"], json=payload, timeout=60)
            response.raise_for_status()
            result = response.json()
            return result["candidates"][0]["content"]["parts"][0]["text"]

        elif provider == "anthropic":
            headers = {
                "x-api-key": config["api_key"],
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01"
            }
            payload = {
                "model": config.get("model", "claude-3-haiku-20240307"),
                "max_tokens": 2000,
                "messages": [{"role": "user", "content": prompt}]
            }
            response = requests.post(config["endpoint"], headers=headers,
                                     json=payload, timeout=60)
            response.raise_for_status()
            return response.json()["content"][0]["text"]

    except Exception as e:
        print(f"LLM call failed: {e}")
        return None

    return None


def parse_recipe_response(text: str) -> List[Dict]:
    """Parse LLM response into recipe list"""
    text = text.strip()

    # Remove markdown code blocks
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]

    try:
        data = json.loads(text.strip())
        return data.get("recipes", [])
    except json.JSONDecodeError:
        # Try to extract JSON from text
        import re
        match = re.search(r'\{[\s\S]*\}', text)
        if match:
            try:
                data = json.loads(match.group())
                return data.get("recipes", [])
            except json.JSONDecodeError:
                pass
        return []


# ============================================================================
# Recipe Generation
# ============================================================================

def generate_recipe_suggestions(
    specific_ingredients: List[str] = None,
    quick_only: bool = False,
    strict_mode: bool = False,
    minimize_waste: bool = False,
    count: int = DEFAULT_RECIPE_COUNT
) -> List[Dict]:
    """
    Generate recipe suggestions based on pantry contents.

    Args:
        specific_ingredients: Focus on these specific ingredients
        quick_only: Only suggest recipes under 30 minutes
        strict_mode: Only use pantry items, no missing ingredients allowed
        minimize_waste: Prioritize items expiring soon
        count: Number of recipes to suggest

    Returns:
        List of recipe dictionaries
    """
    # Load pantry state
    state = load_state()
    items = get_all_items(state, include_inactive=False)
    prefs = get_user_prefs(state)

    if not items and not _has_likely_staples(state):
        return []

    # Get expiring items
    expiring = get_expiring_items(state, days=3)

    # Build ingredient list
    ingredient_lines = []

    # Add active items
    for item in items:
        name = item.get("name") or get_display_name(item.get("canonical", "unknown"))
        qty = item.get("qty")
        unit = item.get("unit")
        storage = item.get("storage", "")

        line = f"- {name}"
        if qty:
            line += f" ({qty}"
            if unit:
                line += f" {unit}"
            line += ")"
        if storage:
            line += f" [{storage}]"

        ingredient_lines.append(line)

    # Add likely staples from index
    index = state.get("itemsIndex", {})
    for canonical, data in index.items():
        if data.get("type") == "multi_use" and data.get("likelyHave", 0) > MULTI_USE_THRESHOLD:
            name = get_display_name(canonical)
            # Don't duplicate
            if not any(name.lower() in line.lower() for line in ingredient_lines):
                ingredient_lines.append(f"- {name} (staple, likely have)")

    # Add enabled staples
    for staple, enabled in state.get("staples", {}).items():
        if enabled:
            name = get_display_name(staple)
            if not any(name.lower() in line.lower() for line in ingredient_lines):
                ingredient_lines.append(f"- {name} (staple)")

    if not ingredient_lines:
        return []

    ingredients_text = "\n".join(ingredient_lines)

    # Build expiring section
    expiring_section = ""
    if expiring:
        expiring_names = [
            item.get("name") or get_display_name(item.get("canonical", ""))
            for item in expiring[:5]
        ]
        expiring_section = f"EXPIRING SOON (use first!):\n- " + "\n- ".join(expiring_names)

    # Build preferences text
    pref_lines = []
    if prefs.get("diet"):
        pref_lines.append(f"Diet: {prefs['diet']}")
    if prefs.get("allergies"):
        pref_lines.append(f"Allergies (AVOID): {', '.join(prefs['allergies'])}")
    if prefs.get("dislikes"):
        pref_lines.append(f"Dislikes: {', '.join(prefs['dislikes'])}")
    if prefs.get("cuisineBias"):
        pref_lines.append(f"Preferred cuisines: {', '.join(prefs['cuisineBias'])}")

    preferences_text = "\n".join(pref_lines) if pref_lines else "None specified"

    # Build constraints
    constraints = []
    if quick_only:
        constraints.append(f"- Only recipes that take {QUICK_MEAL_MINUTES} minutes or less")
    if strict_mode:
        constraints.append("- STRICT MODE: Only use ingredients from the list above, no shopping required")
    else:
        constraints.append(f"- May suggest up to {DEFAULT_MAX_MISSING_INGREDIENTS} common missing ingredients")
    if minimize_waste:
        constraints.append("- PRIORITIZE expiring items - they must be used")
    if specific_ingredients:
        constraints.append(f"- MUST use these ingredients: {', '.join(specific_ingredients)}")

    constraints_text = "\n".join(constraints) if constraints else "None"

    # Build prompt
    prompt = RECIPE_PROMPT_TEMPLATE.format(
        count=min(count, MAX_RECIPE_COUNT),
        ingredients=ingredients_text,
        expiring_section=expiring_section,
        preferences=preferences_text,
        constraints=constraints_text
    )

    # Get LLM config and call
    config = get_llm_config()
    if not config:
        # Fallback to simple suggestions without LLM
        return _generate_simple_suggestions(items, expiring, count)

    response = call_llm(prompt, config)
    if not response:
        return _generate_simple_suggestions(items, expiring, count)

    recipes = parse_recipe_response(response)

    # Post-process
    for recipe in recipes:
        # Ensure required fields
        if "title" not in recipe:
            recipe["title"] = "Untitled Recipe"
        if "steps" not in recipe:
            recipe["steps"] = []
        if "missing" not in recipe:
            recipe["missing"] = []
        if "uses" not in recipe:
            recipe["uses"] = []

    return recipes[:count]


def _has_likely_staples(state: Dict) -> bool:
    """Check if we have likely staples in index"""
    index = state.get("itemsIndex", {})
    for data in index.values():
        if data.get("type") == "multi_use" and data.get("likelyHave", 0) > MULTI_USE_THRESHOLD:
            return True
    return bool(state.get("staples", {}))


def _generate_simple_suggestions(items: List[Dict], expiring: List[Dict],
                                  count: int) -> List[Dict]:
    """Generate simple suggestions without LLM"""
    suggestions = []

    # Group items by category
    proteins = [i for i in items if i.get("category") == "meat"]
    produce = [i for i in items if i.get("category") == "produce"]
    pantry_items = [i for i in items if i.get("category") == "pantry"]

    # Simple recipe templates
    if proteins and produce:
        protein = proteins[0]
        veg = produce[0]
        protein_name = protein.get("name", "protein")
        veg_name = veg.get("name", "vegetables")

        suggestions.append({
            "title": f"Simple {protein_name} with {veg_name}",
            "reason": "Uses your available protein and vegetables",
            "time": "25 minutes",
            "missing": ["garlic", "olive oil"],
            "uses": [protein.get("canonical"), veg.get("canonical")],
            "steps": [
                f"Season {protein_name} with salt and pepper",
                "Heat oil in a pan over medium-high heat",
                f"Cook {protein_name} until done",
                f"In same pan, saut the {veg_name}",
                "Serve together"
            ]
        })

    if expiring:
        exp_item = expiring[0]
        exp_name = exp_item.get("name", "ingredient")
        suggestions.append({
            "title": f"Quick {exp_name} Stir-Fry",
            "reason": f"Uses expiring {exp_name} before it goes bad!",
            "time": "15 minutes",
            "missing": ["soy sauce"],
            "uses": [exp_item.get("canonical")],
            "steps": [
                f"Chop {exp_name} into bite-sized pieces",
                "Heat oil in wok or large pan",
                "Stir-fry on high heat for 3-4 minutes",
                "Season to taste",
                "Serve over rice or noodles"
            ]
        })

    if pantry_items:
        pantry = pantry_items[0]
        pantry_name = pantry.get("name", "pantry staple")
        suggestions.append({
            "title": f"Simple {pantry_name} Dish",
            "reason": "Quick pantry meal",
            "time": "20 minutes",
            "missing": [],
            "uses": [pantry.get("canonical")],
            "steps": [
                f"Prepare {pantry_name} according to package",
                "Season with available spices",
                "Serve warm"
            ]
        })

    return suggestions[:count]


def get_full_recipe(recipe_index: int, suggestions: List[Dict]) -> Optional[Dict]:
    """Get full recipe details for a suggestion"""
    if 0 <= recipe_index < len(suggestions):
        return suggestions[recipe_index]
    return None


def format_recipe_for_display(recipe: Dict) -> str:
    """Format a recipe for text display"""
    lines = []

    lines.append(f"# {recipe.get('title', 'Recipe')}")
    lines.append("")

    if recipe.get("reason"):
        lines.append(f"*{recipe['reason']}*")
        lines.append("")

    if recipe.get("time"):
        lines.append(f"**Time:** {recipe['time']}")

    if recipe.get("uses"):
        uses_names = [get_display_name(u) for u in recipe["uses"]]
        lines.append(f"**Uses:** {', '.join(uses_names)}")

    if recipe.get("missing"):
        lines.append(f"**You may need:** {', '.join(recipe['missing'])}")

    lines.append("")
    lines.append("## Steps")

    for i, step in enumerate(recipe.get("steps", []), 1):
        lines.append(f"{i}. {step}")

    return "\n".join(lines)
