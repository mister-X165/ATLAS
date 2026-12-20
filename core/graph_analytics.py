"""Case graph, temporal filters and provenance queries."""

import re
from collections import defaultdict, deque
from datetime import date

from core.ontology import decode, resolve, store


def bounds(value):
    match = re.match(r"^\+?(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", str(value))
    if not match:
        return None
    year, month, day = (int(part or 0) for part in match.groups())
    try:
        first = date(year, month or 1, day or 1)
        if day:
            last = first
        elif month:
            import calendar

            last = date(year, month, calendar.monthrange(year, month)[1])
        else:
            last = date(year, 12, 31)
        return first, last
    except ValueError:
        return None


def is_active_at(qualifiers, as_of):
    when = date.fromisoformat(as_of)

    def dates(key):
        values = qualifiers.get(key) or []
        return [
            parsed
            for value in (values if isinstance(values, list) else [values])
            if (parsed := bounds(value))
        ]

    starts, ends, points = dates("start"), dates("end"), dates("point")
    return (
        (not starts or when >= min(x[0] for x in starts))
        and (not ends or when <= max(x[1] for x in ends))
        and (not points or any(a <= when <= b for a, b in points))
    )


def graph(db, entity_id=None, relation_type=None, depth=1, as_of=None, case_id=None):
    if not 0 <= depth <= 4:
        raise ValueError("Глубина должна быть от 0 до 4")
    if as_of:
        date.fromisoformat(as_of)
    if entity_id:
        seeds = {entity_id}
    elif case_id:
        seeds = {
            r[0]
            for r in db.execute(
                "select entity_id from case_members where case_id=?", (case_id,)
            )
        }
    else:
        seeds = {r[0] for r in db.execute("select id from entities")}
    edges = []
    adjacency = defaultdict(list)
    for row in db.execute(
        "select * from relations where (? is null or relation_type=?)",
        (relation_type, relation_type),
    ):
        edge = decode(row)
        if as_of and (
            edge["status"] == "rejected" or not is_active_at(edge["qualifiers"], as_of)
        ):
            continue
        edges.append(edge)
        adjacency[edge["source_id"]].append(edge["target_id"])
        adjacency[edge["target_id"]].append(edge["source_id"])
    reached = set(seeds)
    frontier = set(seeds)
    for _ in range(depth):
        frontier = {peer for ident in frontier for peer in adjacency[ident]} - reached
        reached.update(frontier)
    nodes = [
        decode(r)
        for r in db.execute("select * from entities order by label")
        if r["id"] in reached
    ]
    edges = (
        [e for e in edges if e["source_id"] in reached and e["target_id"] in reached]
        if depth
        else []
    )
    features = []
    for node in nodes:
        lat, lon = (node["properties"].get(k) for k in ("lat", "lon"))
        if (
            node["type"] == "place"
            and type(lat) in (float, int)
            and type(lon) in (float, int)
            and -90 <= lat <= 90
            and -180 <= lon <= 180
        ):
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [lon, lat]},
                    "properties": {"id": node["id"], "label": node["label"]},
                }
            )
    return {
        "nodes": nodes,
        "edges": edges,
        "geojson": {"type": "FeatureCollection", "features": features},
    }


async def query_graph(
    entity_id=None, relation_type=None, depth=1, as_of=None, case_id=None
):
    with store() as db:
        return graph(db, entity_id, relation_type, depth, as_of, case_id)


def get_neighbors(entity_id, relation_types=None, direction="both"):
    if direction not in {"both", "in", "out"}:
        raise ValueError("Укажите both, in или out")
    with store() as db:
        return [
            decode(row)
            for row in db.execute(
                "select * from relations where source_id=? or target_id=?",
                (entity_id, entity_id),
            )
            if (not relation_types or row["relation_type"] in relation_types)
            and (
                direction == "both"
                or row["source_id" if direction == "out" else "target_id"] == entity_id
            )
        ]


def find_paths(source_id, target_id, max_depth=3):
    adjacency = defaultdict(set)
    with store() as db:
        for source, target in db.execute(
            "select source_id,target_id from relations where status!='rejected'"
        ):
            adjacency[source].add(target)
            adjacency[target].add(source)
    if not 0 <= max_depth <= 4:
        raise ValueError("Глубина должна быть от 0 до 4")
    queue = deque([[source_id]])
    results = []
    visited = 0
    while queue and len(results) < 20 and visited < 10000:
        path = queue.popleft()
        visited += 1
        if path[-1] == target_id:
            results.append(path)
        elif len(path) <= max_depth:
            queue.extend(
                [*path, x] for x in sorted(adjacency[path[-1]]) if x not in path
            )
    return results


def degree_centrality(case_id=None):
    with store() as db:
        data = graph(db, depth=1, case_id=case_id)
    ids = {n["id"] for n in data["nodes"]}
    neighbors = {ident: set() for ident in ids}
    for edge in data["edges"]:
        a, b = edge["source_id"], edge["target_id"]
        if a != b and edge["status"] != "rejected":
            neighbors[a].add(b)
            neighbors[b].add(a)
    return {
        ident: len(peers) / max(1, len(ids) - 1) for ident, peers in neighbors.items()
    }


def evidence_rows(db, ids):
    if not ids:
        return []
    return [
        dict(row)
        for row in db.execute(
            "select * from evidence where id in (" + ",".join("?" for _ in ids) + ")",
            tuple(ids),
        )
    ]


def lineage(db, object_id):
    result = []
    for table in ("entities", "relations", "claims"):
        row = db.execute(f"select * from {table} where id=?", (object_id,)).fetchone()
        if row:
            result.append({"kind": table, "object": decode(row)})
    if result and result[0]["kind"] == "entities":
        result.extend(
            {"kind": "relations", "object": decode(row)}
            for row in db.execute(
                "select * from relations where source_id=? or target_id=?",
                (object_id, object_id),
            )
        )
        result.extend(
            {"kind": "claims", "object": decode(row)}
            for row in db.execute(
                "select claims.* from claims, json_each(claims.entity_ids) where json_each.value=?",
                (object_id,),
            )
        )
    for entry in result:
        obj = entry["object"]
        entry["evidence"] = evidence_rows(db, obj.get("evidence_ids", []))
        entry["observations"] = [
            dict(r)
            for r in db.execute(
                "select * from object_runs where object_id=? order by observed_at",
                (obj["id"],),
            )
        ]
    return result


async def get_lineage(object_id):
    with store() as db:
        data = lineage(db, object_id)
        if data:
            return data
        matches = resolve(db, object_id, approximate=False)
        if len(matches) > 1:
            raise ValueError("Уточните ID: " + ", ".join(n["id"] for n in matches))
        return lineage(db, matches[0]["id"]) if matches else []


def case_view(db, case_id, depth=1, as_of=None):
    row = db.execute("select * from cases where id=?", (case_id,)).fetchone()
    if not row:
        raise ValueError("Кейс не найден")
    case = decode(row)
    data = graph(db, depth=depth, as_of=as_of, case_id=case_id)
    data["case"] = case
    for table, key in (("claims", "claims"), ("hypotheses", "hypotheses")):
        sql = (
            "select claims.* from claims join case_claims on claims.id=case_claims.claim_id where case_claims.case_id=?"
            if table == "claims"
            else "select * from hypotheses where case_id=?"
        )
        data[key] = [decode(r) for r in db.execute(sql, (case_id,))]
    data["members"] = [
        dict(r)
        for r in db.execute(
            "select entity_id,role from case_members where case_id=?", (case_id,)
        )
    ]
    data["memories"] = [
        decode(r)
        for r in db.execute(
            "select * from memories where scope=?", ("case:" + case_id,)
        )
    ]
    ids = {
        ref
        for key in ("edges", "claims")
        for entry in data[key]
        for ref in entry["evidence_ids"]
    }
    data["evidence"] = evidence_rows(db, ids)
    ids = {entry["id"] for key in ("nodes", "edges", "claims") for entry in data[key]}
    data["observations"] = [
        dict(r)
        for r in db.execute("select * from object_runs")
        if r["object_id"] in ids
    ]
    timeline = []
    for edge in data["edges"]:
        for field in ("start", "end", "point"):
            values = edge["qualifiers"].get(field) or []
            for value in values if isinstance(values, list) else [values]:
                if bounds(value):
                    timeline.append(
                        {
                            "date": str(value).lstrip("+"),
                            "kind": field,
                            "label": edge["relation_type"],
                            "id": edge["id"],
                        }
                    )
    for item in data["claims"]:
        timeline.append(
            {
                "date": item["created_at"],
                "kind": "claim",
                "label": item["statement"],
                "id": item["id"],
            }
        )
    for node in data["nodes"]:
        if node["properties"].get("filed"):
            timeline.append(
                {
                    "date": node["properties"]["filed"],
                    "kind": "filing",
                    "label": node["label"],
                    "id": node["id"],
                }
            )
    data["timeline"] = sorted(timeline, key=lambda x: x["date"], reverse=True)
    data["briefings"] = []
    if db.execute("select 1 from sqlite_master where name='briefing_runs'").fetchone():
        data["briefings"] = [
            dict(row)
            for row in db.execute(
                "select id, task, status, report, created_at from briefing_runs where case_id=? order by rowid desc limit 12",
                (case_id,),
            )
        ]

    return data
