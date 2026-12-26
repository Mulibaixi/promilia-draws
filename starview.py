"""Offline projections for yoyo-data. Raw rewards remain the source of truth."""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from catalog import ITEMS as BASE
from labels import POOLS, CATEGORY_NAMES, EXTRA_ITEMS

ITEMS = {**BASE, **EXTRA_ITEMS}
KINDS = {"1": "角色", "9": "灵子"}
BANNERS = {key: value[1] for key, value in POOLS.items()} | {10001: "恒序观测"}
import starstore

PREFIX = "星图 · "
CST = timezone(timedelta(hours=8))


def init(db):
    starstore.init(db)
    db.execute("""CREATE TABLE IF NOT EXISTS star_labels (
        uid TEXT, code TEXT, label TEXT, PRIMARY KEY(uid,code))""")
    db.execute("""CREATE TABLE IF NOT EXISTS star_notes (
        uid TEXT, kind TEXT, code TEXT, name TEXT, rarity INTEGER,
        PRIMARY KEY(uid,kind,code))""")


def unknown_item(raw):
    item = raw["item_id"]
    kind = KINDS.get(raw["item_type"])
    if kind and item and item.strip("0") and item not in ITEMS:
        return kind, item


def supplements(rows):
    """Group unlisted identities in one account, including existing corrections."""
    groups = defaultdict(list)
    for row in reversed(rows):
        raw = row["raw"]
        item = unknown_item(raw)
        if item:
            groups[item].append(row)
        if raw["pool_id"] and raw["pool_id"] not in BANNERS:
            groups["卡池", str(raw["pool_id"])].append(row)
    return groups


def code_for(pool):
    return str(pool if pool < 1000 else pool // 1000)


def clock(raw):
    if not raw:
        return ""
    # The published schema leaves the unit unspecified. Only display plausible dates.
    for divisor in (1,1000):
        if 1577836800 <= raw/divisor < 4102444800:
            return datetime.fromtimestamp(raw//divisor,CST).strftime("%Y-%m-%d %H:%M:%S")
    return ""


def project(db):
    labels = {(u,c):v for u,c,v in db.execute("SELECT uid,code,label FROM star_labels")}
    notes = {(u,k,c):(n,s) for u,k,c,n,s in db.execute("SELECT * FROM star_notes")}
    groups = defaultdict(list)
    for row in starstore.rows(db):
        groups[row["uid"],row["pool_id"],row["record_id"]].append(row)
    result = []
    for (uid,pool,rid), batch in groups.items():
        batch.sort(key=lambda r:-r["reward_index"])
        code = code_for(pool)
        category = CATEGORY_NAMES.get(int(code),labels.get((uid,code),"未收录类别 "+code))
        banner = BANNERS.get(pool)
        local_pool = None
        if not banner:
            local_pool = notes.get((uid, "卡池", str(pool)))
            # The range selector uses display names. Preserve the ID for reruns with equal names.
            banner = f"{local_pool[0]} · #{pool}" if local_pool else "未收录卡池 "+str(pool)
        resolved = []
        for row in batch:
            key = unknown_item(row)
            note = notes.get((uid, *key)) if key else None
            item = row["item_id"]
            value = (key[0], *note) if note else ITEMS.get(item, ("", "物品 #"+(item or "?"), None))
            resolved.append(value)
        indexes = [r["reward_index"] for r in batch]
        times = {r["gacha_time_raw"] for r in batch}
        reason = ""
        if any(r.get("verified") is False for r in batch):
            reason = "来源未核"
        elif indexes not in ([0],list(range(9,-1,-1))):
            reason = "批次不全"
        elif len(times)!=1 or not clock(batch[0]["gacha_time_raw"]):
            reason = "时间待核"
        elif any(r.get("category") not in (None,code) for r in batch):
            reason = "分类冲突"
        elif any(r["item_id"] in ITEMS and KINDS.get(r["item_type"]) != ITEMS[r["item_id"]][0] for r in batch):
            reason = "类型待核"
        elif any(not kind for kind, _, _ in resolved):
            reason = "奖励待核"
        for row, (kind,name,stars) in zip(batch, resolved):
            index = row["reward_index"]
            local = [kind] if kind and row["item_id"] not in ITEMS else []
            if local_pool:
                local.append("卡池")
            result.append(dict(uid=PREFIX+uid,pool=banner,category=category,
                               kind=kind,name=name,rarity=stars,time=clock(row["gacha_time_raw"]),
                               id=f"{rid}:{index}",raw=row,code=code,reason=reason, local="、".join(local)))
    return sorted(result,key=lambda r:(r["time"],r["raw"]["record_id"],
                  r["uid"],r["raw"]["pool_id"],-r["raw"]["reward_index"]))


def pagination(db):
    return {(PREFIX+r["uid"],str(r["code"])):r for r in starstore.coverage(db)}


def empty_status(coverage, uid, code):
    observation = coverage.get((uid, code))
    if observation is None:
        return "未观测"
    return "无记录" if observation["complete"] else "分页未完成"


def status(rows, coverage):
    if not rows:
        return "未观测"
    keys = {(r["uid"],r["code"]) for r in rows}
    snapshots = [coverage.get(k) for k in keys]
    if any(s is None for s in snapshots):
        return "分页未知"
    if not all(s["complete"] for s in snapshots):
        return "分页未完成"
    if any(r["reason"] for r in rows):
        return "分页完成，明细待核"
    return "所选分类分页完成"


def uncertainty_reason(rows):
    seen = {}
    for r in rows:
        if r["reason"]:
            return r["reason"]
        batch = (r["raw"]["pool_id"],r["raw"]["record_id"])
        if seen.setdefault(r["time"],batch)!=batch:
            return "同秒多批"
    return ""


def uncertain(rows):
    return bool(uncertainty_reason(rows))


def document(rows):
    uid = rows[0]["raw"]["uid"]
    if any(r["raw"]["uid"]!=uid for r in rows):
        raise ValueError("不能合并多个账号")
    return dict(format="yoyo-data",schema_version=1,account={"uid":uid},
                characters=[],items=[],gacha=[{k:v for k,v in r["raw"].items()
                  if k!="uid" and v is not None} for r in rows])
