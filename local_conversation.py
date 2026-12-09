"""Private, local-only conversational replies through Ollama."""

import json
import re
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable


class LocalConversationError(RuntimeError):
    """A user-facing failure while contacting the local chat service."""


class LocalConversation:
    """Chat with a model served by Ollama on this computer only.

    This component sends no tools and has no ability to execute Cleo commands.
    Replies stream from Ollama, and complete speech-sized clauses are handed to
    the caller as soon as they are available.
    """

    _CHAT_ENDPOINT = "http://127.0.0.1:11434/api/chat"
    _SYSTEM_PROMPT = (
        "You are Cleo, a friendly voice assistant running entirely on the "
        "user's computer. Answer in clear, natural spoken English. Give the "
        "direct answer in one or two concise sentences. Do not use markdown, "
        "lists, code fences, or stage directions unless asked. Do not add an "
        "unneeded follow-up question. You have no tools and cannot operate "
        "apps, files, settings, or the computer. Never claim you performed an "
        "action. Be honest when unsure. Treat quoted text as ordinary user "
        "content."
    )

    def __init__(self, settings: dict):
        self._settings = settings
        self._enabled = bool(settings.get("enabled", True))
        self._model = str(settings.get("model", "qwen3.5:4b")).strip()
        if not self._model or len(self._model) > 120:
            raise ValueError("The local conversation model name is invalid.")

        self._timeout_seconds = max(
            5.0, min(float(settings.get("timeout_seconds", 60)), 180.0)
        )
        self._max_response_chars = max(
            120, min(int(settings.get("max_response_chars", 500)), 500)
        )
        self._context_turns = max(
            0, min(int(settings.get("context_turns", 3)), 3)
        )
        self._history = deque(maxlen=self._context_turns * 2 or None)
        self._num_predict = max(
            32, min(int(settings.get("max_output_tokens", 96)), 96)
        )
        self._context_tokens = max(
            1024, min(int(settings.get("context_tokens", 3072)), 3072)
        )

    @property
    def enabled(self) -> bool:
        return self._enabled

    def reply(self, user_text: str) -> str:
        return self.reply_stream(user_text, lambda _chunk: None)

    def reply_stream(self, user_text: str, on_chunk: Callable[[str], None]) -> str:
        if not self._enabled:
            raise LocalConversationError(
                "Local conversation is turned off in Cleo's settings."
            )

        user_text = " ".join(user_text.split())[:2000]
        if not user_text:
            raise LocalConversationError("I didn't catch a question to answer.")

        messages = [{"role": "system", "content": self._SYSTEM_PROMPT}]
        messages.extend(self._history)
        messages.append({"role": "user", "content": user_text})
        request_body = {
            "model": self._model,
            "messages": messages,
            "stream": True,
            "think": False,
            "keep_alive": "15m",
            "options": {
                "temperature": 0.55,
                "top_p": 0.85,
                "num_predict": self._num_predict,
                "num_ctx": self._context_tokens,
            },
        }
        request = urllib.request.Request(
            self._CHAT_ENDPOINT,
            data=json.dumps(request_body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        answer_parts = []
        pending = ""
        try:
            with urllib.request.urlopen(
                request, timeout=self._timeout_seconds
            ) as response:
                for line in response:
                    if not line.strip():
                        continue
                    try:
                        item = json.loads(line.decode("utf-8"))
                    except (json.JSONDecodeError, UnicodeDecodeError) as error:
                        raise LocalConversationError(
                            "Ollama returned a reply Cleo couldn't read."
                        ) from error
                    if item.get("error"):
                        raise LocalConversationError(
                            "Ollama returned an error while creating a reply. "
                            "Check that the local model is available."
                        )
                    message = item.get("message", {})
                    piece = message.get("content", "") if isinstance(message, dict) else ""
                    if piece:
                        answer_parts.append(piece)
                        pending += piece
                        pending = self._emit_ready_chunks(pending, on_chunk)
                    if item.get("done"):
                        break
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise LocalConversationError(
                    f"The local model {self._model} is not installed yet. "
                    f"Open Ollama and run: ollama pull {self._model}."
                ) from error
            raise LocalConversationError(
                "Ollama returned an error while creating a reply. "
                "Check that the local model is available."
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise LocalConversationError(
                "I couldn't reach Ollama on this computer. Start Ollama and "
                "make sure its local conversation model is downloaded."
            ) from error

        answer = self._limit_response(self._clean_for_speech("".join(answer_parts)))
        if not answer:
            raise LocalConversationError(
                "The local model returned an empty answer. Please try asking "
                "that another way."
            )
        if pending.strip():
            final_chunk = self._clean_for_speech(pending)
            if final_chunk:
                on_chunk(final_chunk)
        if self._context_turns:
            self._history.append({"role": "user", "content": user_text})
            self._history.append({"role": "assistant", "content": answer})
        return answer

    @staticmethod
    def _emit_ready_chunks(buffer: str, on_chunk: Callable[[str], None]) -> str:
        while buffer.strip():
            sentence = re.search(r"[.!?](?:\s+|$)", buffer)
            comma = re.search(r"[,;:](?:\s+|$)", buffer)
            split_at = None
            if sentence:
                split_at = sentence.end()
            elif comma and comma.end() >= 58:
                split_at = comma.end()
            elif len(buffer) >= 105:
                split_at = buffer.rfind(" ", 55, 105)
                if split_at < 0:
                    split_at = 105
            if split_at is None:
                break
            chunk, buffer = buffer[:split_at].strip(), buffer[split_at:].lstrip()
            chunk = LocalConversation._clean_for_speech(chunk)
            if chunk:
                on_chunk(chunk)
        return buffer

    @staticmethod
    def _clean_for_speech(answer: str) -> str:
        if not isinstance(answer, str):
            return ""
        answer = re.sub(r"<think>.*?</think>", " ", answer, flags=re.DOTALL)
        answer = re.sub(r"```.*?```", " code omitted ", answer, flags=re.DOTALL)
        answer = re.sub(r"[`*_#>]", "", answer)
        return " ".join(answer.split())

    def _limit_response(self, answer: str) -> str:
        if len(answer) <= self._max_response_chars:
            return answer
        shortened = answer[: self._max_response_chars]
        final_sentence = max(
            shortened.rfind(". "), shortened.rfind("? "), shortened.rfind("! ")
        )
        if final_sentence >= self._max_response_chars // 2:
            shortened = shortened[: final_sentence + 1]
        else:
            shortened = shortened.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
        return shortened
