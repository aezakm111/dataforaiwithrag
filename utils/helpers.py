import re


def is_article(text: str) -> bool:
    text = text.strip()
    if re.search(r'\b[A-HJ-NPR-Z0-9]{17}\b', text.upper()):
        return False
    words = text.split()
    if len(words) <= 2 and any(c.isdigit() for c in text) and len(text) >= 4:
        return True
    return False


def extract_vin(text: str):
    text = text.strip()
    match = re.search(r'\b[A-HJ-NPR-Z0-9]{17}\b', text.upper())
    if match:
        return match.group(0)
    if len(text) >= 6 and any(c.isdigit() for c in text) and any(c.isalpha() for c in text):
        return text
    return None

def escape_md(text: str) -> str:
    """Экранирует спецсимволы Markdown"""
    for ch in ['_', '*', '[', ']', '`']:
        text = text.replace(ch, f'\\{ch}')
    return text

def format_results(items: list) -> str:
    seen = {}

    for item in items:
        brand     = (item.get("Brand") or "").strip()
        article   = (item.get("Article") or item.get("CleanArticle") or "").strip()
        name      = (item.get("Name") or "").strip()
        using     = (item.get("Using") or "").strip()
        warehouse = (item.get("Warehouse") or "").strip()
        available = item.get("AvailableCount", 0)

        if not article:
            continue

        key = f"{article}_{brand}"
        if key not in seen:
            seen[key] = {
                "brand":      brand,
                "article":    article,
                "name":       name,
                "using":      using,
                "warehouses": []
            }
        if warehouse:
            warehouse_str = f"{warehouse} ({available} шт)"
            if warehouse not in [w.split(" (")[0] for w in seen[key]["warehouses"]]:
                seen[key]["warehouses"].append(warehouse_str)

    result = []
    for item in list(seen.values())[:6]:
        line = f"• *{item['brand']}* — `{item['article']}`\n  📦 {escape_md(item['name'])}"
        if item["warehouses"]:
            line += f"\n  🏪 Наличие:"
            for w in item["warehouses"][:4]:
                line += f"\n    • {w}"
        if item["using"]:
            line += f"\n  🚗 {escape_md(item['using'][:80])}"
        result.append(line)

    return "\n\n".join(result) if result else ""