"""Persistent knowledge graph. Writes accept validated fields, never model SQL."""

import json
import os
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from contextvars import ContextVar
from difflib import SequenceMatcher
from pathlib import Path
from uuid import uuid4

SCHEMA = Path(__file__).with_suffix(".sql").read_text("utf8")
TYPES = {"person", "organization", "place", "event", "document", "concept"}
current_session = ContextVar("ontology_session", default="")
current_mode = ContextVar("ontology_mode", default="private")
pinned_case = ContextVar("ontology_case", default=None)


@contextmanager
def store(write=False):
    db = sqlite3.connect(os.environ.get("ATLAS_DB", "atlas.db"))
    db.row_factory = sqlite3.Row
    try:
        db.execute("pragma foreign_keys=on")
        if not db.execute(
            "select 1 from sqlite_master where name='object_runs'"
        ).fetchone():
            db.executescript(SCHEMA)
        db.execute("begin immediate" if write else "begin")
        with db:
            yield db
    finally:
        db.close()


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def decode(row):
    item = dict(row)
    for field in (
        "aliases",
        "properties",
        "qualifiers",
        "entity_ids",
        "evidence_ids",
        "for_ids",
        "against_ids",
        "meta",
        "tags",
    ):
        if field in item:
            item[field] = (
                json.loads(item[field])
                if item[field]
                else ({} if field in {"properties", "qualifiers", "meta"} else [])
            )
    return item


def norm(value):
    return " ".join(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold())
    )


def fuzzy(left, right):
    try:
        from rapidfuzz.fuzz import token_set_ratio
    except ImportError:
        return (
            SequenceMatcher(
                None, sorted(left.split()), sorted(right.split()), autojunk=False
            ).ratio()
            * 100
        )
    return token_set_ratio(left, right)


def resolve(db, label, type_hint=None, approximate=True):
    rows = db.execute(
        "select * from entities where (? is null or type=?)", (type_hint, type_hint)
    )
    target = norm(label)
    candidates = []
    if not target:
        return candidates
    for row in rows:
        entity = decode(row)
        names = [
            norm(x)
            for x in [entity["label"], entity["label_en"] or "", *entity["aliases"]]
            if x
        ]
        if label.upper() in {entity["id"].upper(), entity["wikidata_id"] or ""}:
            score = 110
        elif target == names[0]:
            score = 105
        elif target in names:
            score = 100
        elif approximate and type_hint and len(target) >= 4:
            score = max(fuzzy(target, x) for x in names)
        else:
            continue
        if score >= 90:
            candidates.append(dict(entity, match=score))
    return sorted(candidates, key=lambda x: (-x["match"], x["id"]))[:20]


def observation(db, ident, run, url=None):
    db.execute(
        "insert or ignore into object_runs(object_id,run_id,source_url) values(?,?,?)",
        (ident, run, url or ""),
    )


def entity(
    db,
    label,
    type_,
    aliases=None,
    wikidata_id=None,
    properties=None,
    confidence=0.8,
    run_id=None,
    source_url=None,
    label_en=None,
    identity=None,
):
    label = label.strip()
    if type_ == "place" and not (
        properties and "lat" in properties and "lon" in properties
    ):
        from core.geoindex import candidates_for, normalize, select

        alias = normalize(label)
        place, _ = select(alias, candidates_for([label.title()]).get(alias, []), alias)
        if place:
            identities = {
                key: place[key] for key in ("lat", "lon", "country", "region", "url")
            }
            properties = dict(identities, **(properties or {}))
            source_url = source_url or place["url"]
            if not wikidata_id:
                identity = identity or "geonames:" + str(place["id"])
    if (
        not norm(label)
        or len(label) > 500
        or type_ not in TYPES
        or not 0 <= confidence <= 1
    ):
        raise ValueError("Некорректная сущность")
    if wikidata_id and not re.fullmatch(r"Q[1-9]\d*", wikidata_id):
        raise ValueError("Некорректный идентификатор Wikidata")
    run_id = run_id or uuid4().hex
    if wikidata_id or identity:
        ident = "wikidata:" + wikidata_id if wikidata_id else identity
    else:
        matches = resolve(db, label, type_, approximate=False)
        if len(matches) > 1:
            raise ValueError("Уточните ID: " + ", ".join(x["id"] for x in matches))
        ident = matches[0]["id"] if matches else "local:" + uuid4().hex
    old = db.execute("select * from entities where id=?", (ident,)).fetchone()
    old = decode(old) if old else {}
    aliases = list(
        dict.fromkeys(
            [
                *old.get("aliases", []),
                *([old["label"]] if old else []),
                *(aliases or []),
            ]
        )
    )
    values = dict(old.get("properties", {}), **(properties or {}))
    db.execute(
        """insert into entities(id,type,label,label_en,aliases,properties,wikidata_id,confidence,source_run)
        values(?,?,?,?,?,?,?,?,?) on conflict(id) do update set
        type=excluded.type,label=excluded.label,label_en=coalesce(excluded.label_en,entities.label_en),
        aliases=excluded.aliases,properties=excluded.properties,confidence=max(entities.confidence,excluded.confidence),
        updated_at=current_timestamp""",
        (
            ident,
            type_,
            label,
            label_en,
            pack(aliases),
            pack(values),
            wikidata_id,
            confidence,
            run_id,
        ),
    )
    observation(db, ident, run_id, source_url)
    return ident


def evidence(db, run, quote, url="", kind="external", title="", claim_id=None):
    if not quote:
        raise ValueError("Пустая цитата")
    ident = uuid4().hex
    db.execute(
        "insert into evidence(id,claim_id,source_url,source_kind,quote,page_title,run_id) values(?,?,?,?,?,?,?)",
        (ident, claim_id, url, kind, quote, title, run),
    )
    return ident


def relation(
    db,
    source_id,
    target_id,
    relation_type,
    qualifiers=None,
    evidence_ids=None,
    confidence=0.7,
    run_id=None,
    status="active",
    source_url=None,
):
    if (
        not relation_type
        or not 0 <= confidence <= 1
        or status not in {"active", "historical", "disputed", "rejected"}
    ):
        raise ValueError("Некорректная связь")
    run_id = run_id or uuid4().hex
    qualifiers = pack(qualifiers or {})
    old = db.execute(
        "select id,evidence_ids,status,confidence from relations where source_id=? and target_id=? and relation_type=? and qualifiers=?",
        (source_id, target_id, relation_type, qualifiers),
    ).fetchone()
    if old and old["status"] == "disputed":
        status = "disputed"
    ident = old["id"] if old else uuid4().hex
    refs = list(
        dict.fromkeys(
            [*(json.loads(old["evidence_ids"]) if old else []), *(evidence_ids or [])]
        )
    )
    for ref in refs:
        if not db.execute("select 1 from evidence where id=?", (ref,)).fetchone():
            raise ValueError("Доказательство не найдено")
    db.execute(
        """insert into relations(id,source_id,target_id,relation_type,qualifiers,status,confidence,evidence_ids,source_run)
        values(?,?,?,?,?,?,?,?,?) on conflict(id) do update set status=excluded.status,
        confidence=excluded.confidence,evidence_ids=excluded.evidence_ids,updated_at=current_timestamp""",
        (
            ident,
            source_id,
            target_id,
            relation_type,
            qualifiers,
            status,
            confidence,
            pack(refs),
            run_id,
        ),
    )
    observation(db, ident, run_id, source_url)
    return ident


def active_case(db, session=None):
    if session is None and pinned_case.get() is not None:
        return pinned_case.get() or None
    row = db.execute(
        """select cases.id from session_state join cases on cases.id=session_state.case_id
        where session=? and status='open'""",
        (session if session is not None else current_session.get(),),
    ).fetchone()
    return row[0] if row else None


def attach(db, case_id, ids, role="related"):
    if case_id:
        db.executemany(
            "insert or ignore into case_members(case_id,entity_id,role) values(?,?,?)",
            [(case_id, ident, role) for ident in ids],
        )
        db.execute(
            "update cases set updated_at=current_timestamp where id=?", (case_id,)
        )


def claim(
    db,
    run,
    statement,
    status="UNKNOWN",
    ids=(),
    quote="",
    url="",
    kind="external",
    title="",
    case_id=None,
):
    if not statement.strip() or status not in {
        "UNKNOWN",
        "SUPPORTS",
        "CONTRADICTS",
        "CONFIRMED",
        "REJECTED",
    }:
        raise ValueError("Некорректное утверждение")
    ident = uuid4().hex
    case_id = case_id or active_case(db)
    refs = [evidence(db, run, quote, url, kind, title, ident)] if quote else []
    confidence = 1.0 if status in {"CONFIRMED", "REJECTED"} else None
    db.execute(
        """insert into claims(id,statement,status,confidence,entity_ids,evidence_ids,case_id,source_run)
        values(?,?,?,?,?,?,?,?)""",
        (
            ident,
            statement,
            status,
            confidence,
            pack(list(ids)),
            pack(refs),
            case_id,
            run,
        ),
    )
    observation(db, ident, run, url)
    if case_id:
        db.execute("insert into case_claims values(?,?)", (case_id, ident))
        attach(db, case_id, ids)
    return ident


async def upsert_entity(label, type_, **kwargs):
    with store(True) as db:
        return entity(db, label, type_, **kwargs)


async def link(source_id, target_id, relation_type, **kwargs):
    with store(True) as db:
        return relation(db, source_id, target_id, relation_type, **kwargs)


async def resolve_entity(label, type_hint=None):
    with store() as db:
        return resolve(db, label, type_hint)
