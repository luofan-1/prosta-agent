import json
import os

from . import problem_bank as bank

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_FILE = os.path.join(BASE_DIR, "state", "mastery.json")


def _save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")


def reset_state():
    _save_state({"chapters": {}, "attempts": [], "hint_counts": {}})
    bank.reset_all_stats()
    total = bank.taxonomy_payload().get("total", 0)
    chapter_count = len(bank.chapters())
    return {"reset": True, "chapters": chapter_count, "problems": total}
