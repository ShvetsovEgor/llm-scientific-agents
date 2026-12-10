"""Yandex AI Studio Responses API. The key is read from .env and is never logged."""
import base64
import json
import os
import re

from openai import OpenAI

from .paper_loader import ROOT

BASE_URL = "https://ai.api.cloud.yandex.net/v1"
DEFAULT_MODEL = "deepseek-v4.1-flash/latest"
DEFAULT_VLM = "qwen3.6-35b-a3b/latest"


def load_env():
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def parse_json(text):
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        raise ValueError("model response has no JSON object")
    return json.loads(body[start:end + 1])


class YandexClient:
    def __init__(self):
        load_env()
        self.folder = os.environ["YANDEX_CLOUD_FOLDER"]
        self.model_name = os.environ.get("YANDEX_CLOUD_MODEL", DEFAULT_MODEL)
        self.vlm_name = os.environ.get("YANDEX_CLOUD_VLM", DEFAULT_VLM)
        key = os.environ.get("YANDEX_CLOUD_API_KEY")
        if not key:
            raise RuntimeError("YANDEX_CLOUD_API_KEY is missing from .env")
        self.client = OpenAI(api_key=key, base_url=BASE_URL, project=self.folder)
        self.calls = []
        self.settings = {
            "provider": "yandex-ai-studio",
            "base_url": BASE_URL,
            "model": self.model_uri(self.model_name),
            "vlm": self.model_uri(self.vlm_name),
            "planner": {"temperature": 0.2, "max_output_tokens": 700},
            "assessor": {"temperature": 0.0, "max_output_tokens": 1500},
            "self_check": {"temperature": 0.0, "max_output_tokens": 1200},
            "figure": {"temperature": 0.0, "max_output_tokens": 1200, "reasoning_effort": "none"},
        }

    def model_uri(self, name):
        return name if name.startswith("gpt://") else f"gpt://{self.folder}/{name}"

    def complete(self, *, instructions, text, temperature, max_output_tokens, model=None, image_png=None, reasoning=None):
        uri = self.model_uri(model or self.model_name)
        if image_png:
            encoded = base64.b64encode(image_png).decode("ascii")
            payload = [{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": text},
                    {"type": "input_image", "image_url": f"data:image/png;base64,{encoded}"},
                ],
            }]
        else:
            payload = text
        kwargs = {
            "model": uri,
            "temperature": temperature,
            "instructions": instructions,
            "input": payload,
            "max_output_tokens": max_output_tokens,
        }
        if reasoning:
            kwargs["reasoning"] = reasoning
        response = self.client.responses.create(**kwargs)
        data = response.model_dump()
        answer, thought = _split_output(data)
        # DeepSeek spends part of the budget on a hidden reasoning summary. If that
        # summary fills the limit, ask once more with room for the visible answer.
        if not answer and data.get("status") != "completed" and max_output_tokens < 2500:
            return self.complete(
                instructions=instructions,
                text=text,
                temperature=temperature,
                max_output_tokens=min(max_output_tokens * 2, 2500),
                model=model,
                image_png=image_png,
                reasoning=reasoning,
            )
        usage = data.get("usage") or {}
        call = {
            "model": uri,
            "temperature": temperature,
            "max_output_tokens": max_output_tokens,
            "status": data.get("status"),
            "input_tokens": (usage.get("input_tokens") or 0),
            "output_tokens": (usage.get("output_tokens") or 0),
            "reasoning_tokens": ((usage.get("output_tokens_details") or {}).get("reasoning_tokens") or 0),
        }
        self.calls.append(call)
        return {"text": answer, "reasoning": thought, "call": call}

    def json_call(self, *, instructions, text, temperature, max_output_tokens, model=None):
        first = self.complete(
            instructions=instructions,
            text=text,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            model=model,
        )
        try:
            return parse_json(first["text"]), first
        except (ValueError, json.JSONDecodeError) as error:
            second = self.complete(
                instructions=instructions,
                text=text + f"\n\nYour previous reply was not valid JSON ({error}). Return one JSON object.",
                temperature=0,
                max_output_tokens=max(max_output_tokens, 2000),
                model=model,
                reasoning={"effort": "none"},
            )
            return parse_json(second["text"]), second


def _split_output(data):
    answer, thoughts = [], []
    for item in data.get("output") or []:
        if item.get("type") == "reasoning":
            for piece in item.get("summary") or []:
                if piece.get("text"):
                    thoughts.append(piece["text"])
        if item.get("type") == "message":
            for piece in item.get("content") or []:
                if piece.get("type") == "output_text" and piece.get("text"):
                    answer.append(piece["text"])
    return "\n".join(answer).strip(), "\n".join(thoughts).strip()
