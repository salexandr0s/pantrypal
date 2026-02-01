#!/usr/bin/env python3
"""
Model-agnostic OCR/Vision extraction for Pantry Pal
Supports ChatGPT and Gemini for image analysis
"""

import os
import json
import base64
import re
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional, Tuple, Any

try:
    import requests
except ImportError:
    requests = None

try:
    from config import EXTRACTION_RETRY_COUNT
    from canonicalizer import canonicalize_name, categorize_item, infer_storage
    from storage import load_shelf_life, get_shelf_life_days, is_multi_use_item
except ImportError:
    EXTRACTION_RETRY_COUNT = 1


# ============================================================================
# Extraction Prompt
# ============================================================================

EXTRACTION_PROMPT = """Analyze this image of groceries or a receipt and extract all food items.

For each item, provide:
- name: The display name of the item
- canonical: A standardized lowercase_snake_case version
- qty: Quantity if visible (number, or null if unclear)
- unit: Unit if applicable (pack, lb, oz, gallon, bunch, etc.)
- category: One of: produce, meat, dairy, pantry, frozen, other
- storage_hint: Where it should be stored: fridge, freezer, pantry, or unknown
- confidence: Your confidence 0.0-1.0 in this extraction

Return ONLY valid JSON in this exact format:
{
  "items": [
    {
      "name": "Chicken Breast",
      "canonical": "chicken_breast",
      "qty": 2,
      "unit": "pack",
      "category": "meat",
      "storage_hint": "fridge",
      "confidence": 0.95
    }
  ],
  "needs_user_confirmation": ["item names you're unsure about"],
  "notes": ["any relevant observations, like 'receipt partially obscured'"]
}

Important rules:
1. Extract ALL food items visible
2. Use lowercase_snake_case for canonical names
3. Combine duplicates (e.g., "2x milk" becomes qty: 2)
4. For receipts, focus on food items, ignore non-food purchases
5. Set confidence lower for blurry/unclear items
6. Be conservative - if unsure, include in needs_user_confirmation"""


EXTRACTION_PROMPT_RETRY = """The previous extraction had issues. Please try again with this image.

Return ONLY valid JSON - no markdown, no explanation, just the JSON object.

Format:
{
  "items": [{"name": "...", "canonical": "...", "qty": null, "unit": null, "category": "...", "storage_hint": "...", "confidence": 0.0}],
  "needs_user_confirmation": [],
  "notes": []
}"""


# ============================================================================
# Model Detection
# ============================================================================

def detect_available_model() -> Optional[str]:
    """Detect which AI model is available based on environment"""
    # Check for OpenAI/ChatGPT
    if os.environ.get("OPENAI_API_KEY"):
        return "chatgpt"

    # Check for Gemini
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return "gemini"

    # Check for Anthropic (for completeness, though not primary for vision)
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"

    return None


def get_model_config() -> Dict:
    """Get configuration for the available model"""
    model = detect_available_model()

    if model == "chatgpt":
        return {
            "provider": "openai",
            "api_key": os.environ.get("OPENAI_API_KEY"),
            "model": "gpt-4o",
            "endpoint": "https://api.openai.com/v1/chat/completions"
        }
    elif model == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        return {
            "provider": "google",
            "api_key": api_key,
            "model": "gemini-1.5-flash",
            "endpoint": f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        }
    elif model == "anthropic":
        return {
            "provider": "anthropic",
            "api_key": os.environ.get("ANTHROPIC_API_KEY"),
            "model": "claude-sonnet-4-20250514",
            "endpoint": "https://api.anthropic.com/v1/messages"
        }

    return {}


# ============================================================================
# Image Handling
# ============================================================================

def encode_image_base64(image_path: str) -> Optional[str]:
    """Encode image file to base64"""
    try:
        path = Path(image_path)
        if not path.exists():
            return None

        with open(path, 'rb') as f:
            return base64.b64encode(f.read()).decode('utf-8')
    except Exception:
        return None


def get_image_media_type(image_path: str) -> str:
    """Determine image media type from path"""
    ext = Path(image_path).suffix.lower()
    media_types = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.webp': 'image/webp'
    }
    return media_types.get(ext, 'image/jpeg')


# ============================================================================
# API Calls
# ============================================================================

def call_openai_vision(image_base64: str, media_type: str,
                       prompt: str, config: Dict) -> Optional[Dict]:
    """Call OpenAI/ChatGPT vision API"""
    if requests is None:
        return None

    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": config.get("model", "gpt-4o"),
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{media_type};base64,{image_base64}",
                            "detail": "high"
                        }
                    }
                ]
            }
        ],
        "max_tokens": 2000
    }

    try:
        response = requests.post(
            config["endpoint"],
            headers=headers,
            json=payload,
            timeout=60
        )
        response.raise_for_status()
        result = response.json()

        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        return parse_extraction_response(content)

    except Exception as e:
        return {"error": str(e)}


def call_gemini_vision(image_base64: str, media_type: str,
                       prompt: str, config: Dict) -> Optional[Dict]:
    """Call Google Gemini vision API"""
    if requests is None:
        return None

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": media_type,
                            "data": image_base64
                        }
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 2000
        }
    }

    try:
        response = requests.post(
            config["endpoint"],
            json=payload,
            timeout=60
        )
        response.raise_for_status()
        result = response.json()

        # Extract text from Gemini response
        candidates = result.get("candidates", [])
        if candidates:
            content = candidates[0].get("content", {})
            parts = content.get("parts", [])
            if parts:
                text = parts[0].get("text", "")
                return parse_extraction_response(text)

        return {"error": "No content in response"}

    except Exception as e:
        return {"error": str(e)}


def call_anthropic_vision(image_base64: str, media_type: str,
                          prompt: str, config: Dict) -> Optional[Dict]:
    """Call Anthropic Claude vision API"""
    if requests is None:
        return None

    headers = {
        "x-api-key": config["api_key"],
        "Content-Type": "application/json",
        "anthropic-version": "2023-06-01"
    }

    payload = {
        "model": config.get("model", "claude-sonnet-4-20250514"),
        "max_tokens": 2000,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": image_base64
                        }
                    },
                    {
                        "type": "text",
                        "text": prompt
                    }
                ]
            }
        ]
    }

    try:
        response = requests.post(
            config["endpoint"],
            headers=headers,
            json=payload,
            timeout=60
        )
        response.raise_for_status()
        result = response.json()

        content = result.get("content", [])
        if content:
            text = content[0].get("text", "")
            return parse_extraction_response(text)

        return {"error": "No content in response"}

    except Exception as e:
        return {"error": str(e)}


# ============================================================================
# Response Parsing
# ============================================================================

def parse_extraction_response(text: str) -> Dict:
    """Parse extraction response text to JSON"""
    # Try to extract JSON from the response
    text = text.strip()

    # Remove markdown code blocks if present
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]

    if text.endswith("```"):
        text = text[:-3]

    text = text.strip()

    try:
        data = json.loads(text)

        # Validate structure
        if "items" not in data:
            data["items"] = []
        if "needs_user_confirmation" not in data:
            data["needs_user_confirmation"] = []
        if "notes" not in data:
            data["notes"] = []

        return data

    except json.JSONDecodeError as e:
        # Try to find JSON object in the text
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                data = json.loads(json_match.group())
                if "items" not in data:
                    data["items"] = []
                return data
            except json.JSONDecodeError:
                pass

        return {
            "error": f"Failed to parse JSON: {str(e)}",
            "raw_text": text[:500],
            "items": [],
            "needs_user_confirmation": [],
            "notes": []
        }


# ============================================================================
# Main Extraction Functions
# ============================================================================

def extract_from_image(image_path: str,
                       model_override: str = None) -> Dict:
    """
    Extract grocery items from an image using AI vision.

    Args:
        image_path: Path to the image file
        model_override: Force use of specific model ("chatgpt", "gemini", "anthropic")

    Returns:
        Extraction result with items, confidence, and any errors
    """
    # Encode image
    image_base64 = encode_image_base64(image_path)
    if not image_base64:
        return {"error": f"Could not read image: {image_path}", "items": []}

    media_type = get_image_media_type(image_path)

    # Get model config
    if model_override:
        os.environ.setdefault("OPENAI_API_KEY", "") if model_override == "chatgpt" else None
        config = get_model_config()
    else:
        config = get_model_config()

    if not config:
        return {
            "error": "No AI model configured. Set OPENAI_API_KEY or GEMINI_API_KEY.",
            "items": []
        }

    # Call appropriate API
    provider = config.get("provider")
    prompt = EXTRACTION_PROMPT

    for attempt in range(EXTRACTION_RETRY_COUNT + 1):
        if attempt > 0:
            prompt = EXTRACTION_PROMPT_RETRY

        if provider == "openai":
            result = call_openai_vision(image_base64, media_type, prompt, config)
        elif provider == "google":
            result = call_gemini_vision(image_base64, media_type, prompt, config)
        elif provider == "anthropic":
            result = call_anthropic_vision(image_base64, media_type, prompt, config)
        else:
            return {"error": f"Unknown provider: {provider}", "items": []}

        # Check if we got valid items
        if result and result.get("items") and not result.get("error"):
            result["model"] = config.get("model", "unknown")
            result["provider"] = provider
            return result

    # All attempts failed
    if result and result.get("error"):
        return result

    return {"error": "Extraction failed after retries", "items": []}


def extract_from_text(text: str) -> Dict:
    """
    Extract grocery items from manual text input.

    Args:
        text: User's text input (e.g., "chicken breast, spinach, 2 cartons of eggs")

    Returns:
        Extraction result with items
    """
    items = []

    # Split by common delimiters
    parts = re.split(r'[,;]|\band\b', text, flags=re.IGNORECASE)

    for part in parts:
        part = part.strip()
        if not part:
            continue

        item = parse_manual_item(part)
        if item:
            items.append(item)

    return {
        "items": items,
        "needs_user_confirmation": [],
        "notes": ["Parsed from manual text input"],
        "model": "manual",
        "provider": "local"
    }


def parse_manual_item(text: str) -> Optional[Dict]:
    """Parse a single item from manual text input"""
    from canonicalizer import canonicalize_name, categorize_item, infer_storage

    text = text.strip().lower()
    if not text or len(text) < 2:
        return None

    # Extract quantity and unit patterns
    qty = None
    unit = None

    # Match patterns like "2 lbs", "1 gallon", "dozen"
    qty_patterns = [
        r'^(\d+)\s*(lb|lbs|pound|pounds)\s+(.+)$',
        r'^(\d+)\s*(oz|ounce|ounces)\s+(.+)$',
        r'^(\d+)\s*(gallon|gallons|gal)\s+(.+)$',
        r'^(\d+)\s*(carton|cartons|box|boxes|pack|packs|bag|bags)\s+(?:of\s+)?(.+)$',
        r'^(\d+)\s*(bunch|bunches)\s+(?:of\s+)?(.+)$',
        r'^(\d+)\s*(.+)$',  # Just a number
        r'^(a|an)\s+(.+)$',  # "a chicken" -> qty 1
        r'^(dozen|half\s+dozen)\s+(.+)$',
    ]

    name = text
    for pattern in qty_patterns:
        match = re.match(pattern, text, re.IGNORECASE)
        if match:
            groups = match.groups()
            if len(groups) == 3:
                qty_str, unit_str, name = groups
                if qty_str.isdigit():
                    qty = int(qty_str)
                unit = unit_str.strip() if unit_str else None
            elif len(groups) == 2:
                qty_str, name = groups
                if qty_str.isdigit():
                    qty = int(qty_str)
                elif qty_str.lower() in ('a', 'an'):
                    qty = 1
                elif qty_str.lower() == 'dozen':
                    qty = 12
                elif 'half' in qty_str.lower():
                    qty = 6
            break

    # Clean up the name
    name = name.strip()
    name = re.sub(r'^of\s+', '', name)  # Remove leading "of"

    if not name:
        return None

    # Generate canonical name
    canonical = canonicalize_name(name)
    category = categorize_item(canonical)
    storage = infer_storage(canonical, category)

    # Capitalize display name
    display_name = ' '.join(word.capitalize() for word in name.split())

    return {
        "name": display_name,
        "canonical": canonical,
        "qty": qty,
        "unit": unit,
        "category": category,
        "storage_hint": storage,
        "confidence": 0.9  # High confidence for manual input
    }


# ============================================================================
# Post-Processing
# ============================================================================

def enrich_extraction(extraction: Dict) -> Dict:
    """
    Enrich extracted items with expiry estimates and multi-use detection.

    Args:
        extraction: Raw extraction result from extract_from_image/text

    Returns:
        Enriched extraction with expiry dates and additional metadata
    """
    from canonicalizer import canonicalize_name, categorize_item, infer_storage

    shelf_data = load_shelf_life()
    today = date.today()

    enriched_items = []
    for item in extraction.get("items", []):
        # Ensure canonical name
        if not item.get("canonical"):
            item["canonical"] = canonicalize_name(item.get("name", "unknown"))

        # Ensure category
        if not item.get("category") or item["category"] == "other":
            item["category"] = categorize_item(item["canonical"])

        # Ensure storage
        if not item.get("storage_hint") or item["storage_hint"] == "unknown":
            item["storage_hint"] = infer_storage(item["canonical"], item["category"])

        storage = item.get("storage_hint", "fridge")

        # Calculate expiry date
        shelf_days = get_shelf_life_days(item["canonical"], storage, shelf_data)
        expiry_date = today + timedelta(days=shelf_days)

        item["purchaseDate"] = today.isoformat()
        item["expiryDate"] = expiry_date.isoformat()
        item["expiryConfidence"] = "med"  # Conservative for extracted items
        item["status"] = "active"
        item["storage"] = storage

        # Check if multi-use
        if is_multi_use_item(item["canonical"], shelf_data):
            item["multiUse"] = True
            item["expiryConfidence"] = "low"  # Multi-use items have indefinite life

        enriched_items.append(item)

    extraction["items"] = enriched_items
    return extraction


def dedupe_items(items: List[Dict]) -> List[Dict]:
    """
    Deduplicate items by canonical name and purchase date.

    Args:
        items: List of items to dedupe

    Returns:
        Deduplicated list with quantities combined
    """
    seen = {}

    for item in items:
        key = (item.get("canonical"), item.get("purchaseDate"))

        if key in seen:
            # Combine quantities
            existing = seen[key]
            existing_qty = existing.get("qty") or 1
            new_qty = item.get("qty") or 1
            existing["qty"] = existing_qty + new_qty

            # Take higher confidence
            if (item.get("confidence") or 0) > (existing.get("confidence") or 0):
                existing["confidence"] = item["confidence"]
        else:
            seen[key] = item.copy()

    return list(seen.values())


# ============================================================================
# Correction Parsing
# ============================================================================

def parse_correction(text: str, items: List[Dict]) -> Tuple[List[Dict], List[str]]:
    """
    Parse user corrections and apply to items.

    Args:
        text: User's correction text
        items: Current list of items

    Returns:
        (updated_items, messages)

    Supported corrections:
    - "spinach is 2 bags" -> update qty/unit
    - "turkey not chicken" -> rename item
    - "set milk expiry Feb 10" -> update expiry
    - "remove eggs" -> remove item
    - "add butter" -> add new item
    """
    messages = []
    corrections = []

    # Split into individual corrections
    parts = re.split(r'[,;]|\band\b', text, flags=re.IGNORECASE)

    for part in parts:
        part = part.strip().lower()
        if not part:
            continue

        # Pattern: "X is Y bags/units"
        match = re.match(r'(\w+)\s+is\s+(\d+)\s*(\w+)?', part)
        if match:
            item_name, qty, unit = match.groups()
            corrections.append(("update_qty", item_name, int(qty), unit))
            continue

        # Pattern: "X not Y" or "change X to Y"
        match = re.match(r'(\w+)\s+not\s+(\w+)', part) or \
                re.match(r'change\s+(\w+)\s+to\s+(\w+)', part)
        if match:
            old_name, new_name = match.groups()
            corrections.append(("rename", old_name, new_name))
            continue

        # Pattern: "set X expiry DATE"
        match = re.match(r'set\s+(\w+)\s+expir[yie]+\s+(.+)', part)
        if match:
            item_name, date_str = match.groups()
            corrections.append(("set_expiry", item_name, date_str))
            continue

        # Pattern: "remove X" or "delete X"
        match = re.match(r'(?:remove|delete)\s+(.+)', part)
        if match:
            item_name = match.group(1)
            corrections.append(("remove", item_name))
            continue

        # Pattern: "add X"
        match = re.match(r'add\s+(.+)', part)
        if match:
            item_text = match.group(1)
            corrections.append(("add", item_text))
            continue

    # Apply corrections
    for correction in corrections:
        action = correction[0]

        if action == "update_qty":
            _, item_name, qty, unit = correction
            for item in items:
                if item_name in item.get("canonical", "") or \
                   item_name in item.get("name", "").lower():
                    item["qty"] = qty
                    if unit:
                        item["unit"] = unit
                    messages.append(f"Updated {item['name']}: qty={qty}" +
                                    (f", unit={unit}" if unit else ""))
                    break

        elif action == "rename":
            _, old_name, new_name = correction
            for item in items:
                if old_name in item.get("canonical", "") or \
                   old_name in item.get("name", "").lower():
                    from canonicalizer import canonicalize_name
                    item["name"] = new_name.title()
                    item["canonical"] = canonicalize_name(new_name)
                    messages.append(f"Renamed to {new_name.title()}")
                    break

        elif action == "set_expiry":
            _, item_name, date_str = correction
            parsed_date = parse_date_string(date_str)
            if parsed_date:
                for item in items:
                    if item_name in item.get("canonical", "") or \
                       item_name in item.get("name", "").lower():
                        item["expiryDate"] = parsed_date.isoformat()
                        item["expiryConfidence"] = "high"
                        messages.append(f"Set {item['name']} expiry to {parsed_date}")
                        break
            else:
                messages.append(f"Could not parse date: {date_str}")

        elif action == "remove":
            item_name = correction[1]
            for i, item in enumerate(items):
                if item_name in item.get("canonical", "") or \
                   item_name in item.get("name", "").lower():
                    removed = items.pop(i)
                    messages.append(f"Removed {removed['name']}")
                    break

        elif action == "add":
            item_text = correction[1]
            new_item = parse_manual_item(item_text)
            if new_item:
                items.append(new_item)
                messages.append(f"Added {new_item['name']}")

    return items, messages


def parse_date_string(date_str: str) -> Optional[date]:
    """Parse various date string formats"""
    date_str = date_str.strip().lower()

    # Try common formats
    formats = [
        "%b %d",      # "Feb 10"
        "%B %d",      # "February 10"
        "%m/%d",      # "2/10"
        "%m-%d",      # "2-10"
        "%Y-%m-%d",   # "2026-02-10"
        "%m/%d/%Y",   # "2/10/2026"
    ]

    today = date.today()

    for fmt in formats:
        try:
            parsed = datetime.strptime(date_str, fmt)
            result = parsed.date()

            # If no year in format, assume current year (or next if date passed)
            if "%Y" not in fmt:
                result = result.replace(year=today.year)
                if result < today:
                    result = result.replace(year=today.year + 1)

            return result
        except ValueError:
            continue

    # Try relative dates
    if "tomorrow" in date_str:
        return today + timedelta(days=1)
    if "today" in date_str:
        return today

    match = re.match(r'in\s+(\d+)\s+days?', date_str)
    if match:
        return today + timedelta(days=int(match.group(1)))

    return None
