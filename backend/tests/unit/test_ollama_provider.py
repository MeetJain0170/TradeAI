from app.services.llm.ollama import OllamaQwenProvider


def test_ollama_json_parser_accepts_plain_json() -> None:
    assert OllamaQwenProvider._parse_json('{"summary":"ok"}') == {"summary": "ok"}


def test_ollama_json_parser_accepts_markdown_fence() -> None:
    assert OllamaQwenProvider._parse_json('```json\n{"summary":"ok"}\n```') == {
        "summary": "ok"
    }
