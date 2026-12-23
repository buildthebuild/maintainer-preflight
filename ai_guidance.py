"""Optional Grok-powered remediation guidance. Stdlib only; never required."""
from __future__ import annotations

import hashlib
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

XAI_URL = "https://api.x.ai/v1/chat/completions"
CACHE_NAME = ".preflight-ai-cache.json"
DEFAULT_MODEL = "grok-4.7"
TEMPERATURE = 0.2
MAX_TOKENS = 800
LANG_EXT = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".ps1": "PowerShell",
}


def api_key():
    return os.environ.get("XAI_API_KEY") or os.environ.get("GROK_API_KEY")


def model_id():
    return os.environ.get("XAI_MODEL") or DEFAULT_MODEL


def metadata_for(root: Path):
    counts = {}
    file_count = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        parts = set(path.parts)
        if ".git" in parts or "__pycache__" in parts or "node_modules" in parts:
            continue
        file_count += 1
        lang = LANG_EXT.get(path.suffix.lower())
        if lang:
            counts[lang] = counts.get(lang, 0) + 1
    primary = max(counts, key=counts.get) if counts else "unknown"
    return {"repo_name": root.name, "file_count": file_count, "primary_language": primary}


def findings_hash(findings):
    payload = json.dumps(findings, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_cache(root: Path):
    path = root / CACHE_NAME
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_cache(root: Path, cache):
    path = root / CACHE_NAME
    path.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def validate_guidance(raw, allowed_ids):
    """Keep only finding ids that already exist. Drop extras. No new ids."""
    if not isinstance(raw, dict):
        return {"remediation": [], "top_fixes": [], "dropped_ids": []}
    dropped = []
    remediation = []
    for item in raw.get("remediation") or []:
        if not isinstance(item, dict):
            continue
        fid = item.get("id")
        if fid in allowed_ids:
            remediation.append({"id": fid, "guidance": str(item.get("guidance") or "")})
        elif fid is not None:
            dropped.append(fid)
    top_fixes = []
    for item in raw.get("top_fixes") or []:
        if not isinstance(item, dict):
            continue
        fid = item.get("id")
        if fid in allowed_ids:
            top_fixes.append({"id": fid, "reason": str(item.get("reason") or item.get("guidance") or "")})
        elif fid is not None:
            dropped.append(fid)
    return {"remediation": remediation, "top_fixes": top_fixes[:3], "dropped_ids": dropped}


def _prompt(findings, meta):
    ids = [f["id"] for f in findings]
    return (
        "You are helping a maintainer act on an existing preflight JSON report.\n"
        "Use ONLY the finding ids present in the JSON. Do not invent new ids.\n"
        "For each finding id, give plain-English remediation.\n"
        "Also return a ranked top-3 fix list using only those ids.\n"
        f"Allowed ids: {', '.join(ids)}\n"
        "Respond with JSON only, shape:\n"
        '{"remediation":[{"id":"...","guidance":"..."}],'
        '"top_fixes":[{"id":"...","reason":"..."}]}\n'
        f"Metadata: {json.dumps(meta, sort_keys=True)}\n"
        f"Findings JSON: {json.dumps(findings, sort_keys=True)}"
    )


def _post_chat(body, key, timeout=60):
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        XAI_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    context = ssl.create_default_context()
    with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def _call_with_retry(body, key, warn):
    delays = (1, 2)
    attempt = 0
    while True:
        try:
            status, payload = _post_chat(body, key)
            if status == 200:
                return payload
            warn(f"xAI HTTP {status}; falling back to non-AI report.")
            return None
        except urllib.error.HTTPError as error:
            code = error.code
            if code in {429, 500, 502, 503, 504} and attempt < len(delays):
                wait = delays[attempt]
                warn(f"xAI HTTP {code}; retrying in {wait}s ({attempt + 1}/2).")
                time.sleep(wait)
                attempt += 1
                continue
            warn(f"xAI HTTP {code}; falling back to non-AI report.")
            return None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
            warn(f"xAI request failed ({error}); falling back to non-AI report.")
            return None


def _content_to_json(payload):
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part) for part in content
        )
    text = str(content).strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
        return None


def apply_guidance(report, root, warn=None):
    """Attach ai_guidance when a key is present. Never changes the base findings."""
    warn = warn or (lambda message: print(message, file=__import__("sys").stderr))
    root = Path(root)
    findings = report.get("findings") or []
    allowed = {f["id"] for f in findings if "id" in f}
    key = api_key()
    if not key:
        warn("No XAI_API_KEY or GROK_API_KEY set; skipping AI guidance.")
        return report

    cache_key = findings_hash(findings)
    cache = load_cache(root)
    if cache.get("hash") == cache_key and isinstance(cache.get("guidance"), dict):
        report["ai_guidance"] = cache["guidance"]
        report["ai_guidance_cached"] = True
        return report

    meta = metadata_for(root)
    body = {
        "model": model_id(),
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "messages": [
            {"role": "system", "content": "Return JSON only. Never invent finding ids."},
            {"role": "user", "content": _prompt(findings, meta)},
        ],
    }
    payload = _call_with_retry(body, key, warn)
    if payload is None:
        return report
    parsed = _content_to_json(payload)
    if parsed is None:
        warn("xAI response was not valid JSON; falling back to non-AI report.")
        return report
    guidance = validate_guidance(parsed, allowed)
    report["ai_guidance"] = {
        "model": model_id(),
        "remediation": guidance["remediation"],
        "top_fixes": guidance["top_fixes"],
        "dropped_ids": guidance["dropped_ids"],
    }
    save_cache(root, {"hash": cache_key, "guidance": report["ai_guidance"]})
    return report
