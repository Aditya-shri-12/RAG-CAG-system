"""Deterministic offline LLM backend and OpenAI-compatible HTTP client."""

import re

import httpx

from veritasroute.adapters.llm_base import GenerationResult

_CONTEXT_LINE_RE = re.compile(r"^\[(?P<doc_id>[^\]]+)\]\s*(?P<text>.+)$", re.MULTILINE)
_CAG_LINE_RE = re.compile(r"^\[(?P<doc_id>[^\]@]+)@[^\]]+\]\s*(?P<text>.+)$", re.MULTILINE)
_WORD_RE = re.compile(r"[a-z0-9]+")
_MOCK_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "do",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "its",
        "must",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "when",
        "where",
        "which",
        "who",
        "with",
    }
)


class DeterministicMockLLM:
    """Offline grounded mock LLM that synthesizes answers directly from retrieved evidence.

    Supports both standard RAG ``Context:`` prompts and ``[CAG_PACK ...]`` prefix prompts,
    emitting ``[NEED_RETRIEVAL: <query>]`` when a CAG prefix lacks relevant facts.
    """

    def __init__(self, model_name: str = "deterministic-grounded-mock") -> None:
        self.model_name = model_name

    @staticmethod
    def _tokens(text: str) -> set[str]:
        return {t for t in _WORD_RE.findall(text.lower()) if t not in _MOCK_STOPWORDS and len(t) > 1}

    async def generate(
        self,
        messages: list[dict[str, str]],
        prefix_key: str | None = None,
        max_tokens: int = 512,
    ) -> GenerationResult:
        del prefix_key, max_tokens
        system_prompt = "\n".join(m.get("content", "") for m in messages if m.get("role") == "system")
        user_prompt = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_prompt = msg.get("content", "")
                break

        if "[CAG_PACK" in system_prompt:
            question = user_prompt.replace("Question:", "").strip()
            q_tokens = self._tokens(question)
            best_doc: tuple[int, str, str] | None = None
            for m in _CAG_LINE_RE.finditer(system_prompt):
                doc_id = m.group("doc_id").strip()
                body = m.group("text").strip()
                overlap = len(q_tokens & self._tokens(body))
                if best_doc is None or overlap > best_doc[0]:
                    best_doc = (overlap, doc_id, body)

            threshold = 2 if len(q_tokens) >= 3 else 1
            if best_doc is not None and best_doc[0] >= threshold:
                text = f"Based on CAG [{best_doc[1]}]: {best_doc[2]}"
            else:
                text = f"[NEED_RETRIEVAL: {question}]"
        else:
            matches = list(_CONTEXT_LINE_RE.finditer(user_prompt))
            if not matches:
                text = "I do not have authorized source documents to answer that question."
            else:
                top = matches[0]
                doc_id = top.group("doc_id").strip()
                body = top.group("text").strip()
                text = f"Based on [{doc_id}]: {body}"

        prompt_tok = max(1, len((system_prompt + " " + user_prompt).split()))
        comp_tok = max(1, len(text.split()))
        return GenerationResult(
            text=text,
            prompt_tokens=prompt_tok,
            completion_tokens=comp_tok,
            model=self.model_name,
        )


class OpenAICompatBackend:
    """OpenAI-compatible client supporting Gemini, Groq, OpenRouter, Ollama, and vLLM."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
        send_prefix_header: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.send_prefix_header = send_prefix_header

    async def generate(
        self,
        messages: list[dict[str, str]],
        prefix_key: str | None = None,
        max_tokens: int = 512,
    ) -> GenerationResult:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if prefix_key and self.send_prefix_header:
            headers["X-Prefix-Cache-Key"] = prefix_key

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.1,
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices", [])
        if choices and isinstance(choices, list) and isinstance(choices[0], dict):
            first = choices[0]
            msg = first.get("message")
            text = (msg.get("content") or "") if isinstance(msg, dict) else (first.get("text") or "")
        else:
            text = ""
        usage = data.get("usage", {})
        return GenerationResult(
            text=str(text).strip(),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            model=str(data.get("model", self.model)),
        )
