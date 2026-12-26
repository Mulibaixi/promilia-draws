from collections import Counter


def detail_matches(rows, needle, gold):
    # Calendar jumps must not match unrelated dates in names or record IDs.
    def matches(row):
        if needle.startswith("日期 "):
            return row["time"].startswith(needle[3:])
        return not needle or any(needle in row[k].casefold() for k in ("name", "id", "pool", "time"))

    return [r for r in reversed(rows) if (not gold or (r["rarity"] == 5 and not r.get("reason")))
            and matches(r)]


def summarize(rows):
    counts = Counter(r["rarity"] for r in rows)
    if len({(r.get("uid"),r.get("category"),r.get("pool")) for r in rows})>1:
        return counts, [], None
    hits = [i for i, r in enumerate(rows, 1) if r["rarity"] == 5]
    gaps = [b - a for a, b in zip(hits, hits[1:])]
    return counts, gaps, len(rows) - hits[-1] if hits else None

def scopes(rows, categories):
    """Map display labels to unambiguous (category, banner) keys."""
    result = {"账号总览": (None, None)}
    extra = sorted({r["category"] for r in rows} - set(categories) - {""})
    for category in (*categories, *extra, ""):
        names = sorted({r["pool"] for r in rows if r["category"] == category})
        if not names:
            continue
        title = category or "未分类"
        result[title] = category, None
        for name in names:
            result[f"{title}  /  {name}"] = category, name
    return result


def filtered(rows, uid, scope):
    category, pool = scope
    return [r for r in rows if r["uid"] == uid
            and (category is None or r["category"] == category)
            and (pool is None or r["pool"] == pool)]
