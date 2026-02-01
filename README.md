# Pantry Pal

A smart pantry inventory tracker for Clawdbot with OCR/vision extraction, expiration alerts, and AI-powered recipe suggestions.

## Features

- **Image Recognition** - Send a photo of groceries or receipts; AI extracts items automatically
- **Expiration Tracking** - Smart estimates based on food type and storage method
- **Recipe Suggestions** - Get meal ideas using ingredients you have, prioritizing expiring items
- **Multi-Use Learning** - Remembers staples like spices and condiments
- **Local Storage Only** - All data stays on your device, no cloud required

## Installation

### Prerequisites

- Python 3.8+
- Clawdbot installed and configured

### Install Dependencies

```bash
pip install requests Pillow
```

### Add Skill to Clawdbot

Copy the skill directory to your Clawdbot skills location:

```bash
cp -r skills/pantry-pal ~/.config/clawdbot/skills/
```

## Quick Start

### Add Groceries

**Via Image:**
```
/pantry add --image /path/to/groceries.jpg
```

**Manual Entry:**
```
/pantry add chicken breast, spinach, 2 cartons of eggs
```

### View Pantry

```
/pantry show
```

### Get Recipe Ideas

```
/pantry cook --waste    # Prioritize expiring items
/pantry cook --quick    # Under 30 minutes
/pantry cook --strict   # Only use what you have
```

## Commands Reference

| Command | Description |
|---------|-------------|
| `/pantry add [items]` | Add groceries (manual or with `--image`) |
| `/pantry show` | View pantry contents |
| `/pantry expiring [days]` | Show items expiring soon (default: 2 days) |
| `/pantry search <query>` | Search for specific items |
| `/pantry cook` | Get recipe suggestions |
| `/pantry use <item>` | Mark item as consumed |
| `/pantry freeze <item>` | Move item to freezer (extends expiry) |
| `/pantry trash <item>` | Mark item as spoiled |
| `/pantry undo` | Undo last batch add |
| `/pantry prefs` | View/set preferences |
| `/pantry reset` | Reset pantry data |

## Configuration

### Model Provider

Pantry Pal uses your configured AI model for image extraction and recipe generation. Set one of these environment variables:

```bash
# For ChatGPT/OpenAI
export OPENAI_API_KEY=your_key

# For Google Gemini
export GEMINI_API_KEY=your_key

# For Anthropic Claude
export ANTHROPIC_API_KEY=your_key
```

### User Preferences

```
/pantry prefs --timezone America/New_York
/pantry prefs --diet vegetarian
/pantry prefs --allergies peanuts,shellfish
/pantry prefs --dislikes cilantro
/pantry prefs --cuisine italian,asian
/pantry prefs --reminder daily|critical|off
```

## Data Storage

All data is stored locally:

```
~/.config/clawdbot-pantry/
├── pantry_state.json    # Inventory and preferences
└── shelf_life.json      # Custom expiration overrides (optional)
```

### Pantry State Schema (v1)

```json
{
  "version": 1,
  "userPrefs": {
    "timezone": "UTC",
    "reminderMode": "daily",
    "diet": null,
    "allergies": [],
    "dislikes": [],
    "cuisineBias": []
  },
  "batches": [
    {
      "id": "abc123",
      "addedAt": "2026-02-01T10:00:00",
      "source": {"type": "photo", "model": "gpt-4o", "confidence": "high"},
      "lines": [
        {
          "id": "item123",
          "canonical": "chicken_breast",
          "name": "Chicken Breast",
          "qty": 2,
          "unit": "pack",
          "category": "meat",
          "storage": "fridge",
          "purchaseDate": "2026-02-01",
          "expiryDate": "2026-02-03",
          "status": "active"
        }
      ]
    }
  ],
  "itemsIndex": {},
  "staples": {}
}
```

## Shelf Life Data

Default expiration estimates are in `config/shelf_life.json`. Key items:

| Item | Fridge | Freezer |
|------|--------|---------|
| Chicken | 2 days | 180 days |
| Ground Beef | 2 days | 120 days |
| Fish | 1-2 days | 90 days |
| Milk | 7 days | 30 days |
| Eggs | 28 days | - |
| Spinach | 5 days | 180 days |

To customize, copy the file to your data directory:

```bash
cp skills/pantry-pal/config/shelf_life.json ~/.config/clawdbot-pantry/
```

Then edit as needed.

## Scheduled Reminders

Set up automatic expiration alerts:

```bash
# Daily digest at 8 AM
clawdbot cron add "pantry-daily" "0 8 * * *" \
  --model sonnet \
  "Check for expiring items: python ~/.config/clawdbot/skills/pantry-pal/scripts/pantry.py expiring 3"

# Critical alerts only (items expiring within 48 hours)
clawdbot cron add "pantry-critical" "0 9,18 * * *" \
  --model sonnet \
  "Alert for items expiring today: python ~/.config/clawdbot/skills/pantry-pal/scripts/pantry.py expiring 1"
```

## Running Tests

```bash
cd skills/pantry-pal

# Run all tests
python3 tests/test_canonicalizer.py
python3 tests/test_storage.py
python3 tests/test_extractor.py
```

## Architecture

```
skills/pantry-pal/
├── SKILL.md              # Clawdbot skill metadata
├── config/
│   └── shelf_life.json   # Expiration data
├── scripts/
│   ├── pantry.py         # CLI entry point
│   ├── config.py         # Settings
│   ├── storage.py        # Local JSON persistence
│   ├── extractor.py      # Vision/OCR extraction
│   ├── canonicalizer.py  # Name normalization
│   ├── recipes.py        # Recipe generation
│   └── reminders.py      # Expiration alerts
└── tests/
    ├── test_canonicalizer.py
    ├── test_storage.py
    └── test_extractor.py
```

## Privacy

- **No cloud storage** - All data stays on your machine
- **No image storage** - Photos are processed and discarded immediately
- **Model-agnostic** - Use ChatGPT, Gemini, or Claude (your choice)

## Troubleshooting

### "No AI model configured"

Set one of the API key environment variables (OPENAI_API_KEY, GEMINI_API_KEY, or ANTHROPIC_API_KEY).

### Image extraction fails

- Ensure the image is clear and well-lit
- Supported formats: JPEG, PNG, WebP
- For receipts, ensure text is legible

### Reset pantry

```bash
/pantry reset        # Keep preferences
/pantry reset --all  # Full reset
```

Or delete the data directory:

```bash
rm -rf ~/.config/clawdbot-pantry
```

## License

MIT License - See LICENSE file for details.
