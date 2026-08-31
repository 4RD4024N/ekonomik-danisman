"""Ortak yapılandırılmış-çıktı yardımcıları — event_extraction.py ve llm_synthesis.py
tarafından paylaşılır.

Neden client.messages.parse() kullanılmıyor: SDK'nın bu yardımcı fonksiyonu, Pydantic
modelinden ürettiği JSON şemasına yalnızca üst seviyede additionalProperties: false
ekliyor, iç içe (nested/$defs) obje tiplerine eklemiyor. Karmaşık/çok alanlı şemalarda
(ör. SynthesisReport) bu, modelin ara sıra eksik/kesik JSON üretmesine yol açtı — canlı
testte doğrulandı (kesik JSON, "EOF while parsing a string" hatası). Bunun yerine API
doğrudan output_config.format ile çağrılır (özyinelemeli olarak düzeltilmiş şema ile)
ve yanıt Pydantic ile elle doğrulanır.
"""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def strict_json_schema(model: type[BaseModel]) -> dict:
    """Pydantic'in ürettiği JSON şemasına, iç içe her obje tipi dahil, özyinelemeli
    olarak additionalProperties: false ekler."""
    schema = model.model_json_schema()

    def _add_strict(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                node["additionalProperties"] = False
            for v in node.values():
                _add_strict(v)
        elif isinstance(node, list):
            for v in node:
                _add_strict(v)

    _add_strict(schema)
    return schema


def parse_structured_response(response, model: type[T]) -> T:
    """messages.create(output_config=...) yanıtından metin bloğunu çıkarıp modele
    doğrular. ValueError fırlatır (StopIteration/pydantic ValidationError sarmalanmış)."""
    try:
        text = next(b.text for b in response.content if b.type == "text")
    except StopIteration as exc:
        raise ValueError("yanıtta text bloğu bulunamadı") from exc
    return model.model_validate_json(text)
