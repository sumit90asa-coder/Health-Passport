import asyncio
import json
from typing import Any
import httpx

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiError(RuntimeError):
    pass


class GeminiClient:
    """Minimal async Gemini REST client for embeddings and structured JSON generation."""

    def __init__(self, api_key: str, chat_model: str, embed_model: str, timeout: float = 30.0) -> None:
        self._api_key = api_key
        self._chat_model = chat_model
        self._embed_model = embed_model
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise GeminiError("GEMINI_API_KEY is not configured.")
        return {"Content-Type": "application/json", "x-goog-api-key": self._api_key}

    async def _post_with_retry(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for attempt in range(3):
                resp = await client.post(url, headers=self._headers(), json=payload)
                if resp.status_code < 400:
                    return resp.json()
                if resp.status_code in (429, 500, 502, 503) and attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                raise GeminiError(f"Gemini API error {resp.status_code}: {resp.text[:300]}")
        raise GeminiError("Gemini API request failed after retries.")

    async def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        if not texts:
            return []
        model_path = f"models/{self._embed_model}"
        if len(texts) == 1:
            url = f"{GEMINI_BASE_URL}/{model_path}:embedContent"
            data = await self._post_with_retry(
                url,
                {"model": model_path, "taskType": task_type, "content": {"parts": [{"text": texts[0]}]}},
            )
            return [data["embedding"]["values"]]

        url = f"{GEMINI_BASE_URL}/{model_path}:batchEmbedContents"
        requests = [
            {"model": model_path, "taskType": task_type, "content": {"parts": [{"text": t}]}}
            for t in texts
        ]
        data = await self._post_with_retry(url, {"requests": requests})
        return [item["values"] for item in data["embeddings"]]

    async def generate_json(
        self, system_prompt: str, user_prompt: str, response_schema: dict[str, Any]
    ) -> dict[str, Any]:
        url = f"{GEMINI_BASE_URL}/models/{self._chat_model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
            },
        }
        data = await self._post_with_retry(url, payload)
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(raw_text)
