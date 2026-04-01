import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request


def normalize_api_key(value: str) -> str:
    """Strip and use a single line; HTTP headers cannot contain newlines."""
    if not value:
        return ""
    first = value.strip().splitlines()[0].strip()
    return "".join(first.split())


_REDACT_SECRET = re.compile(
    r"\b(sk-ant-api[0-9]+-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{20,})\b"
)


def redact_secrets(message: str) -> str:
    return _REDACT_SECRET.sub("[redacted]", message or "")


def get_arg(index: int, default: str = "") -> str:
    return sys.argv[index] if len(sys.argv) > index else default


def get_query() -> str:
    return " ".join(map(str, sys.argv[2:]))


def add_item(items: list, title: str, subtitle: str, icon_path: str = "./icon.png") -> None:
    items.append(
        {
            "type": "default",
            "title": title,
            "subtitle": subtitle,
            "arg": title,
            "icon": {"path": icon_path},
        }
    )


def ai_prompt(target_language: str, input_text: str) -> str:
    return (
        f"Translate the text into {target_language}. "
        "Only return the translation without explanation.\n\n"
        f"Text:\n{input_text}"
    )


def normalize_lang(lang_code: str) -> str:
    return (lang_code or "").strip().lower().replace("_", "-")


def language_matches(detected: str, expected: str) -> bool:
    d = normalize_lang(detected)
    e = normalize_lang(expected)
    return bool(d and e) and (d == e or d.startswith(f"{e}-") or e.startswith(f"{d}-"))


def detect_language_google(input_text: str) -> str:
    query = urllib.parse.quote(input_text)
    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=auto&tl=en&dt=t&q={query}"
    )
    request = urllib.request.Request(
        url=url,
        method="GET",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        body = json.loads(response.read().decode("utf-8"))
    # Response usually includes detected source language at index 2.
    return body[2] if isinstance(body, list) and len(body) > 2 else ""


def choose_target_language(input_text: str, language_a: str, language_b: str) -> str:
    lang_a = normalize_lang(language_a)
    lang_b = normalize_lang(language_b)
    if not lang_a:
        return lang_b or "en"
    if not lang_b:
        return lang_a

    try:
        detected = detect_language_google(input_text)
    except Exception:
        detected = ""

    if language_matches(detected, lang_a):
        return lang_b
    if language_matches(detected, lang_b):
        return lang_a
    return lang_a


def translate_with_openai(input_text: str, target_language: str) -> tuple[str, str]:
    api_key = normalize_api_key(os.getenv("OPENAI_API_KEY", ""))
    if not api_key:
        raise ValueError("Missing OPENAI_API_KEY environment variable")

    model = os.getenv("OPENAI_MODEL", "gpt-5.4-nano")
    prompt = ai_prompt(target_language, input_text)

    # Support both newer (OpenAI client) and older openai SDKs.
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content.strip(), model
    except (ImportError, AttributeError):
        import openai

        openai.api_key = api_key
        response = openai.ChatCompletion.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response["choices"][0]["message"]["content"].strip(), model


def translate_with_claude(input_text: str, target_language: str) -> tuple[str, str]:
    api_key = normalize_api_key(
        os.getenv("CLAUDE_API_KEY", "") or os.getenv("ANTHROPIC_API_KEY", "")
    )
    if not api_key:
        raise ValueError("Missing CLAUDE_API_KEY (or ANTHROPIC_API_KEY) environment variable")

    requested_model = os.getenv("CLAUDE_MODEL", "").strip()
    candidate_models = [
        requested_model,
        "claude-sonnet-4-6",
        "claude-sonnet-4-5-20250929",
        "claude-haiku-4-5-20251001",
        "claude-opus-4-6",
    ]
    # Preserve order while removing empty/duplicate entries.
    models = []
    for model in candidate_models:
        if model and model not in models:
            models.append(model)

    payload = {
        "model": models[0],
        "max_tokens": 1200,
        "messages": [{"role": "user", "content": ai_prompt(target_language, input_text)}],
    }
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }

    def send(payload_data: dict) -> dict:
        data = json.dumps(payload_data).encode("utf-8")
        request = urllib.request.Request(
            url="https://api.anthropic.com/v1/messages",
            data=data,
            method="POST",
            headers=headers,
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    last_error = ""
    body = None
    for model in models:
        payload["model"] = model
        try:
            body = send(payload)
            break
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            last_error = error_body[:500] or f"HTTP {exc.code}: {exc.reason}"
            # Retry on missing model, otherwise fail fast.
            if "not_found_error" in error_body and "model" in error_body:
                continue
            raise RuntimeError(last_error)

    if body is None:
        raise RuntimeError(last_error or "Claude request failed")
    text = "".join(part.get("text", "") for part in body.get("content", []) if part.get("type") == "text").strip()
    return text, payload["model"]


def translate_with_google(input_text: str, target_language: str) -> str:
    query = urllib.parse.quote(input_text)
    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=auto&tl={urllib.parse.quote(target_language)}&dt=t&q={query}"
    )
    request = urllib.request.Request(
        url=url,
        method="GET",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.loads(response.read().decode("utf-8"))
    return "".join(part[0] for part in body[0] if part and part[0]).strip()


mode = get_arg(1)
raw_input_text = get_query()
input_text = raw_input_text.strip()
items = []
provider = mode.replace("_base", "")

if not input_text:
    print(json.dumps({"items": []}))
    sys.exit(0)

# Reduce noisy live calls while user is still typing.
if len(input_text) < 3 or raw_input_text.endswith(" "):
    print(json.dumps({"items": []}))
    sys.exit(0)

# Skip requests when the last token is only one character
# (common while user is still composing a word, e.g. "dette er e").
tokens = input_text.split()
if tokens and len(tokens[-1]) < 2:
    print(json.dumps({"items": []}))
    sys.exit(0)

# AI providers are slower/costly; wait for more complete input.
if provider in {"openai", "claude"}:
    min_ai_chars = int(os.getenv("MIN_AI_CHARS", "10"))
    min_ai_last_token_len = int(os.getenv("MIN_AI_LAST_TOKEN_LEN", "3"))
    if " " not in input_text or len(input_text) < min_ai_chars:
        print(json.dumps({"items": []}))
        sys.exit(0)
    if tokens and len(tokens[-1]) < min_ai_last_token_len:
        print(json.dumps({"items": []}))
        sys.exit(0)

target_language = os.getenv("target_language", "en")
base_language = os.getenv("base_language", "no")
active_language = choose_target_language(input_text, target_language, base_language)

provider_enabled = {
    "google": True,
    "openai": bool(normalize_api_key(os.getenv("OPENAI_API_KEY", ""))),
    "claude": bool(
        normalize_api_key(os.getenv("CLAUDE_API_KEY", "") or os.getenv("ANTHROPIC_API_KEY", ""))
    ),
}

if provider != "all" and not provider_enabled.get(provider, False):
    print(json.dumps({"items": []}))
    sys.exit(0)
elif provider in {"google", "openai", "claude", "all"}:
    def add_google_result() -> None:
        try:
            add_item(items, translate_with_google(input_text, active_language), "Google", "./281DAF59-4B8C-4B95-A09F-A9180C5A6F9F.png")
        except urllib.error.HTTPError as exc:
            add_item(items, "Google translation failed", f"HTTP {exc.code}: {exc.reason}", "./281DAF59-4B8C-4B95-A09F-A9180C5A6F9F.png")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", "Network error")
            add_item(items, "Google translation failed", f"Network error: {reason}", "./281DAF59-4B8C-4B95-A09F-A9180C5A6F9F.png")
        except socket.timeout:
            add_item(items, "Google translation failed", "Request timed out", "./281DAF59-4B8C-4B95-A09F-A9180C5A6F9F.png")
        except Exception as exc:
            add_item(items, "Google translation failed", redact_secrets(str(exc)), "./281DAF59-4B8C-4B95-A09F-A9180C5A6F9F.png")

    def add_openai_result() -> None:
        try:
            translated_text, used_model = translate_with_openai(input_text, active_language)
            add_item(items, translated_text, f"OpenAI ({used_model})", "./276B99B8-9DF7-4D36-BFAD-273DAB4C007F.png")
        except Exception as exc:
            add_item(items, "OpenAI translation failed", redact_secrets(str(exc)), "./276B99B8-9DF7-4D36-BFAD-273DAB4C007F.png")

    def add_claude_result() -> None:
        try:
            translated_text, used_model = translate_with_claude(input_text, active_language)
            add_item(items, translated_text, f"Claude ({used_model})", "./C3A31F84-2853-4D4A-9B63-9E5CB8136A15.png")
        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            if "not_found_error" in error_body and "model" in error_body:
                add_item(
                    items,
                    "Claude translation failed",
                    "No compatible Claude model found. Try CLAUDE_MODEL=claude-sonnet-4-6.",
                    "./C3A31F84-2853-4D4A-9B63-9E5CB8136A15.png",
                )
            else:
                add_item(items, "Claude translation failed", redact_secrets(error_body[:200]), "./C3A31F84-2853-4D4A-9B63-9E5CB8136A15.png")
        except Exception as exc:
            add_item(items, "Claude translation failed", redact_secrets(str(exc)), "./C3A31F84-2853-4D4A-9B63-9E5CB8136A15.png")

    if provider == "google":
        add_google_result()
    elif provider == "openai":
        add_openai_result()
    elif provider == "claude":
        add_claude_result()
    else:
        if provider_enabled.get("google", False):
            add_google_result()
        if provider_enabled.get("openai", False):
            add_openai_result()
        if provider_enabled.get("claude", False):
            add_claude_result()
else:
    add_item(items, "Unsupported translation provider", provider)

if not any(provider_enabled.values()):
    add_item(items, "Please enable at least one provider", "Google, OpenAI, or Claude")

print(json.dumps({"items": items}))
