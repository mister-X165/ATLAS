import json

import httpx


class LLMProvider:
    def __init__(self, url, key, model):
        self.url = url
        self.key = key
        self.model = model

    async def stream(self, messages):
        headers = {"Authorization": "Bearer " + self.key} if self.key else {}
        async with httpx.AsyncClient(timeout=100, trust_env=False) as client:
            async with client.stream(
                "POST",
                self.url + "/chat/completions",
                headers=headers,
                json=dict(
                    model=self.model,
                    messages=messages,
                    stream=True,
                    max_tokens=900,
                    temperature=0.3,
                ),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith("data:") and "[DONE]" not in line:
                        yield (
                            json.loads(line[5:])["choices"][0]["delta"].get("content")
                            or ""
                        )
