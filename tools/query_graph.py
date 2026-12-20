from core.graph_analytics import degree_centrality, find_paths, graph
from core.ontology import active_case, pack, resolve, store

TOOL = {
    "name": "query_graph",
    "risk": "read",
    "keys": "граф связ путь сосед центральност graph",
    "help": "сущность | as_of=YYYY-MM-DD | depth=1 | type=связь ; paths ID ID ; centrality",
}


def run(args):
    args = args.strip()
    with store() as db:
        case = active_case(db)
        if args == "centrality":
            return pack(degree_centrality(case))
        if args.startswith("paths "):
            _, left, right = args.split()
            return pack(find_paths(left, right))
        label, *options = (x.strip() for x in args.split("|"))
        opts = dict(opt.split("=", 1) for opt in options)
        if opts.keys() - {"depth", "as_of", "type"}:
            raise ValueError(TOOL["help"])
        candidates = resolve(db, label, approximate=False) if label else []
        if label and len(candidates) != 1:
            return pack({"candidates": candidates})
        return pack(
            graph(
                db,
                candidates[0]["id"] if candidates else None,
                opts.get("type"),
                int(opts.get("depth", "1")),
                opts.get("as_of"),
                case,
            )
        )
