import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

if not os.getenv("ATLAS_TEST"):
    load_dotenv("config/.env")
config = yaml.safe_load(Path("config/config.yaml").read_text("utf8"))
if os.getenv("ATLAS_TEST"):
    config["routines"] = []
agents = {}
for path in Path("agents").glob("*.md"):
    _, meta, prompt = path.read_text("utf8").split("---", 2)
    agents[path.stem] = dict(yaml.safe_load(meta), prompt=prompt)
root = Path(os.environ.get("ATLAS_WORKSPACE", config["workspace"])).resolve()
root.mkdir(exist_ok=True, parents=True)
