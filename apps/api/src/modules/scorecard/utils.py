from typing import Optional


def infer_tee_box_category(name: Optional[str]) -> str:
    if not name:
        return "other"
    value = name.lower()
    # Check ladies/women first to avoid matching "men" in "Women's"
    if any(keyword in value for keyword in ["lady", "ladies", "women", "female"]):
        return "ladies"
    if any(keyword in value for keyword in ["men", "gent", "male"]):
        return "mens"
    if "senior" in value:
        return "senior"
    if "junior" in value or "youth" in value:
        return "junior"
    return "other"

