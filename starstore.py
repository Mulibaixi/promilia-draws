"""Local yoyo-data v1 subset. The caller owns the SQLite transaction."""
from datetime import datetime
import re
import sqlite3


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS star_draws (
        uid TEXT, pool_id INTEGER, record_id TEXT, reward_index INTEGER,
        item_type TEXT, item_id TEXT, gacha_time_raw INTEGER, category TEXT, verified INTEGER,
        PRIMARY KEY(uid,pool_id,record_id,reward_index))""")
    if not any(col[1]=="verified" for col in db.execute("PRAGMA table_info(star_draws)")):
        db.execute("ALTER TABLE star_draws ADD COLUMN verified INTEGER")
    db.execute("""CREATE TABLE IF NOT EXISTS star_coverage (
        uid TEXT, code TEXT, pages INTEGER, complete INTEGER, observedAt NUMERIC,
        PRIMARY KEY(uid,code))""")


def _count(value):
    if type(value) is not int or not 0 <= value < 2**53:
        raise ValueError("星图计数须为非负安全整数")
    return value


def _decimal(value):
    if isinstance(value, str) and re.fullmatch("[0-9]+", value):
        return value
    return str(_count(value))


def _store(db, uid, row):
    if not isinstance(row, dict):
        raise ValueError("抽卡行须为对象")
    if "uid" in row and _decimal(row["uid"]) != uid:
        raise ValueError("行账号与文件账号不一致")
    key = (uid, _count(row.get("pool_id")), _decimal(row.get("record_id")),
           _count(row.get("reward_index")))
    extra = tuple(parse(row[k]) if k in row else None for k, parse in (
        ("item_type", _decimal), ("item_id", _decimal),
        ("gacha_time_raw", _count), ("category", _decimal)))
    verified = row.get("verified")
    if "verified" in row and type(verified) is not bool:
        raise ValueError("verified 须为布尔值")
    where = " WHERE uid=? AND pool_id=? AND record_id=? AND reward_index=?"
    old = db.execute("SELECT item_type,item_id,gacha_time_raw,category,verified FROM star_draws"+where, key).fetchone()
    if old is None:
        db.execute("INSERT INTO star_draws VALUES (?,?,?,?,?,?,?,?,?)", key+extra+(verified,))
        return 1
    if any(a is not None and b is not None and a != b for a,b in zip(old, extra)):
        raise ValueError("相同抽卡记录内容冲突")
    merged = tuple(a if a is not None else b for a,b in zip(old, extra))
    if old[4] or verified is None:
        verified = old[4]
    merged += (verified,)
    if merged != tuple(old):
        db.execute("UPDATE star_draws SET item_type=?,item_id=?,gacha_time_raw=?,category=?,verified=?"+where,
                   merged+key)
    return 0


def _observe(db, uid, doc):
    section = doc.get("promilia")
    if isinstance(section, dict) and "schema_version" in section:
        if type(section["schema_version"]) is not int or section["schema_version"] != 1:
            raise ValueError("不支持该星图扩展版本")
    for name in ("coverage", "gacha"):
        if not isinstance(section, dict):
            return
        section = section.get(name)
    if not isinstance(section, dict) or section.get("status") != "observed":
        return
    categories = section.get("categories", {})
    if not isinstance(categories, dict):
        raise ValueError("星图分页类别应为对象")
    for code, obs in categories.items():
        if not isinstance(obs, dict) or obs.get("status") == "unobserved":
            continue
        if not re.fullmatch(r"0|[1-9][0-9]{0,15}", code):
            raise ValueError("星图分页类别编号无效")
        pages = _count(obs.get("pages"))
        complete = obs.get("complete")
        stamp = obs.get("observedAt", section.get("observedAt"))
        if type(complete) is not bool or (stamp is not None and
                (type(stamp) not in (float, int) or not 0 <= stamp <= 8640000000000)):
            raise ValueError("星图分页观测无效")
        if stamp is not None and 1577836800000 <= stamp < 4102444800000:
            stamp /= 1000
        if stamp is None and isinstance(doc.get("exported_at"),str):
            try:
                exported = datetime.fromisoformat(doc["exported_at"])
                if exported.tzinfo is not None:
                    stamp = exported.timestamp()
            except (ValueError, OverflowError, OSError):
                pass
        db.execute("""INSERT INTO star_coverage VALUES (?,?,?,?,?)
            ON CONFLICT(uid,code) DO UPDATE SET pages=excluded.pages,
            complete=excluded.complete,observedAt=excluded.observedAt
            WHERE excluded.observedAt > COALESCE(star_coverage.observedAt,-1)
               OR (excluded.observedAt IS star_coverage.observedAt
                   AND excluded.complete < star_coverage.complete)""",
            (uid, _decimal(code), pages, complete, stamp))


def ingest(db, doc):
    if (not isinstance(doc, dict) or doc.get("format") != "yoyo-data"
            or type(doc.get("schema_version")) is not int or doc["schema_version"] != 1
            or not isinstance(doc.get("account"), dict)
            or not all(isinstance(doc.get(k), list) for k in ("characters", "items", "gacha"))):
        raise ValueError("星图文件需为 yoyo-data 版本 1，包含账号及三个必需数组")
    uid = _decimal(doc["account"].get("uid"))
    if len(uid)>24 or not uid.strip("0"):
        raise ValueError("星图 UID 应为 1 至 24 位正整数字符串")
    if not db.in_transaction:
        db.execute("BEGIN")
    db.execute("SAVEPOINT star_import")
    try:
        added = 0
        for i, row in enumerate(doc["gacha"],1):
            try:
                added += _store(db, uid, row)
            except ValueError as exc:
                raise ValueError(f"星图第 {i} 条记录错误，{exc}") from exc
        _observe(db, uid, doc)
    except Exception:
        db.execute("ROLLBACK TO star_import")
        raise
    finally:
        db.execute("RELEASE star_import")
    return added, len(doc["gacha"])-added


def _query(db, sql):
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    return [dict(r) for r in cursor.execute(sql)]


def rows(db):
    data = _query(db, "SELECT * FROM star_draws ORDER BY uid,pool_id,gacha_time_raw,record_id,reward_index DESC")
    for row in data:
        if row["verified"] is not None:
            row["verified"] = bool(row["verified"])
    return data


def coverage(db):
    data = _query(db, "SELECT * FROM star_coverage ORDER BY uid,code")
    for row in data:
        row["complete"] = bool(row["complete"])
    return data
