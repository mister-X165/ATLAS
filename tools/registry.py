import importlib
from pathlib import Path

from core.agent_loader import config

tools = {}
for file in Path("tools").glob("*.py"):
    if file.stem.startswith("_") or file.stem == "registry":
        continue
    module = importlib.import_module("tools." + file.stem)
    meta = module.TOOL
    assert meta["risk"] in {"read", "write_workspace", "execute_cmd", "external_send"}
    tools[meta["name"]] = dict(
        meta, run=module.run, preview=getattr(module, "preview", None), approval=getattr(module, "requires_approval", None)
    )


def budget(text, agent):
    analytical = any(key in text.casefold() for key in ("кейс","гипотез","граф","досье","связ","противореч","investigate","lineage"))
    priority = ("case","hypotheses","query_graph","contradictions","lineage","investigate","verify","research")
    def score(t):
        hits = sum(word in text.casefold() for word in t["keys"].split())
        return hits + (3 if hits and analytical and t["name"] in priority else 0)

    selected = []
    for t in sorted(tools.values(), key=score, reverse=True):
        if t["name"] in agent.get("tools", tools) and score(t):
            selected.append("/" + t["name"] + " " + t["help"])
    # One byte per token is a conservative upper bound for byte-level BPE.
    result = []
    for entry in selected:
        if len(result) >= config["tool_limit"]:
            break
        if len("\n".join(result + [entry]).encode()) <= config["tool_tokens"]:
            result.append(entry)
    return "\n".join(result)
