import re
from typing import Dict, List

CORRECTIONS: Dict[str, str] = {
    "tital": "total",
    "amt": "amount",
    "lund": "land",
}
                                                                        

def normalize_query(query: str) -> str:
    lowered = (query or "").lower().strip()
    if not lowered:
        return ""
    normalized = re.sub(r"[^a-z0-9\s]", " ", lowered)
    words = normalized.split()
    corrected: List[str] = [CORRECTIONS.get(word, word) for word in words]
    return " ".join(corrected)


