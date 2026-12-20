from core.graph_analytics import get_lineage
from core.ontology import pack

TOOL = {
    "name": "lineage",
    "risk": "read",
    "keys": "происхождени доказательств lineage",
    "help": "ID объекта или точное название",
}


async def run(args):
    return pack(await get_lineage(args.strip()))
