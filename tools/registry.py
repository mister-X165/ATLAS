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
        meta, run=module.run, preview=getattr(module, "preview", None)
    )


def budget(text, agent):
    def score(t):
        return sum(word in text.lower() for word in t["keys"].split())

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
