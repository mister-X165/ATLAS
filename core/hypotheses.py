from core.ontology import decode, norm, pack


def refresh(db, case_id):
    claims = [
        decode(r)
        for r in db.execute("select * from claims where case_id=?", (case_id,))
    ]
    changes = []
    for row in db.execute(
        "select * from hypotheses where case_id=? and status='active'", (case_id,)
    ).fetchall():
        item = decode(row)
        supports, against = set(item["for_ids"]), set(item["against_ids"])
        for claim in claims:
            if norm(claim["statement"]) != norm(item["statement"]):
                continue
            if claim["status"] in {"SUPPORTS", "CONFIRMED"}:
                supports.add(claim["id"])
            elif claim["status"] in {"CONTRADICTS", "REJECTED"}:
                against.add(claim["id"])
        if supports == set(item["for_ids"]) and against == set(item["against_ids"]):
            continue
        confidence = (1 + len(supports)) / (2 + len(supports) + len(against))
        db.execute(
            """update hypotheses set for_ids=?,against_ids=?,confidence=?,updated_at=current_timestamp
                     where id=?""",
            (pack(sorted(supports)), pack(sorted(against)), confidence, item["id"]),
        )
        changes.append(item["id"])
    return changes


async def update_hypotheses_on_new_evidence(case_id, new_claim_ids):
    if new_claim_ids:
        from core.ontology import store

        with store(True) as db:
            return refresh(db, case_id)
    return []
