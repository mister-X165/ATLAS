from core.graph import get_graph

TOOL = dict(
    name="graph",
    risk="execute_cmd",
    keys="граф связ компания люди владелец руководитель",
    help="название компании или идентификатор Wikidata Q...",
)


async def run(args):
    graph = await get_graph(args)
    if not graph["nodes"]:
        return "Организация не найдена"
    names = {n["id"]: n["label"] for n in graph["nodes"]}
    lines = [graph["nodes"][0]["label"]]
    for edge in graph["edges"]:
        lines.append(
            f"{edge['relation']} → {names[edge['target']]} · {edge['statement']} "
            + (
                " ".join(edge["references"])
                if edge["references"]
                else "(ссылка на запись Wikidata)"
            )
            + "\n  "
            + edge.get("source_kind", "")
            + " · "
            + edge.get("verification", "")
            + "\n  Оценка модели: "
            + {
                "SUPPORTS": "поддерживается фрагментом",
                "CONTRADICTS": "противоречит фрагменту",
                "UNKNOWN": "не установлена",
            }.get(edge.get("semantic_status"), "не установлена")
            + ("\n  «" + edge["evidence"] + "»" if edge.get("evidence") else "")
            + (
                "\n  Источник цитаты: " + edge["evidence_url"]
                if edge.get("evidence_url")
                else ""
            )
            + (
                "\n  Период: " + str(edge["qualifiers"])
                if any(edge.get("qualifiers", {}).values())
                else "\n  Период не указан"
            )
        )
    return (
        "\n".join(lines)
        if graph["edges"]
        else lines[0] + "\nСвязи с указанными ссылками на источники не найдены."
    )
