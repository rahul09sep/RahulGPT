import argparse
import json
import os
import sys
import urllib.error
import urllib.request


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "openrouter/free"


def load_env_file(path: str = ".env") -> None:
    """Load simple KEY=VALUE entries from a local .env file."""
    if not os.path.isfile(path):
        return

    with open(path, encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip("\"").strip("'")
            os.environ.setdefault(key, value)


def chat(prompt: str, model: str, api_key: str, history: list[dict] | None = None) -> str:
    messages = list(history or [])
    messages.append({"role": "user", "content": prompt})
    payload = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": 0.7,
        }
    ).encode("utf-8")

    request = urllib.request.Request(
        OPENROUTER_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.getenv("OPENROUTER_REFERRER", ""),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "Python OpenRouter CLI"),
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenRouter returned HTTP {error.code}: {details}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach OpenRouter: {error.reason}") from error

    try:
        return result["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError(f"Unexpected OpenRouter response: {result}") from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Send prompts to a free OpenRouter model."
    )
    parser.add_argument("prompt", nargs="*", help="Prompt text")
    parser.add_argument(
        "--model",
        default=os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL),
        help=f"OpenRouter model id (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Keep a chat session open",
    )
    return parser


def main() -> int:
    load_env_file()
    args = build_parser().parse_args()
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        print(
            "Missing OPENROUTER_API_KEY. Add it to the environment or a .env file.",
            file=sys.stderr,
        )
        return 1

    if args.interactive:
        print(f"OpenRouter chat ({args.model}). Type 'exit' to quit.")
        while True:
            try:
                prompt = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if prompt.lower() in {"exit", "quit"}:
                break
            if not prompt:
                continue
            try:
                print(f"LLM: {chat(prompt, args.model, api_key)}")
            except RuntimeError as error:
                print(f"Error: {error}", file=sys.stderr)
        return 0

    prompt = " ".join(args.prompt).strip()
    if not prompt:
        print("Enter a prompt, or use --interactive.", file=sys.stderr)
        return 1

    try:
        print(chat(prompt, args.model, api_key))
    except RuntimeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())