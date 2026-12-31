"""The prompt the model is trained and run with."""
import json

from .schema import ordered

SYSTEM = "Extract the gemological report into JSON. Copy values exactly as printed. Omit fields the report does not state."


def messages(text: str) -> list[dict]:
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]


def target(fields: dict) -> str:
    return json.dumps(ordered(fields), ensure_ascii=False)
