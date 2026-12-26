"""Offline projections for yoyo-data. Raw rewards remain the source of truth."""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from catalog import ITEMS as BASE
from labels import POOLS, CATEGORY_NAMES, EXTRA_ITEMS

ITEMS = {**BASE, **EXTRA_ITEMS}
import starstore

PREFIX = "星图 · "
CST = timezone(timedelta(hours=8))


def init(db):
    starstore.init(db)
    db.execute("""CREATE TABLE IF NOT EXISTS star_labels (
        uid TEXT, code TEXT, label TEXT, PRIMARY KEY(uid,code))""")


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
    groups = defaultdict(list)
    for row in starstore.rows(db):
        groups[row["uid"],row["pool_id"],row["record_id"]].append(row)
    result = []
    for (uid,pool,rid), batch in groups.items():
        batch.sort(key=lambda r:-r["reward_index"])
        code = code_for(pool)
        category = CATEGORY_NAMES.get(int(code),labels.get((uid,code),"未收录类别 "+code))
        banner = POOLS[pool][1] if pool in POOLS else ("恒序观测" if pool==10001 else "未收录卡池 "+str(pool))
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
        elif any(r["item_id"] in ITEMS and
                 r["item_type"] != {"角色":"1","灵子":"9"}[ITEMS[r["item_id"]][0]] for r in batch):
            reason = "类型待核"
        elif any(not r["item_type"] or r["item_id"] not in ITEMS for r in batch):
            reason = "奖励待核"
        for row in batch:
            item = row["item_id"]
            kind,name,stars = ITEMS.get(item,("","物品 #"+(item or "?"),None))
            index = row["reward_index"]
            result.append(dict(uid=PREFIX+uid,pool=banner,category=category,
                               kind=kind,name=name,rarity=stars,time=clock(row["gacha_time_raw"]),
                               id=f"{rid}:{index}",raw=row,code=code,reason=reason))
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
