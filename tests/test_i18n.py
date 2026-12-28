"""Tests validating frontend i18n dictionaries and HTML translation hooks."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_HTML = ROOT / "public" / "index.html"
I18N_JS = ROOT / "public" / "js" / "i18n.js"
SW_JS = ROOT / "public" / "sw.js"

EXPECTED_LOCALES = ("es-419", "pt-BR", "en-US")


def _extract_messages() -> dict[str, dict[str, str]]:
    """Evaluate MESSAGES directly via Node when available, falling back to regex parsing."""
    try:
        proc = subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                f"import {{ MESSAGES }} from {json.dumps(I18N_JS.as_uri())}; console.log(JSON.stringify(MESSAGES));",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(proc.stdout)
    except (FileNotFoundError, subprocess.CalledProcessError):
        # Pure-Python fallback when Node is not on PATH
        src = I18N_JS.read_text(encoding="utf-8")
        messages: dict[str, dict[str, str]] = {}
        for locale in EXPECTED_LOCALES:
            block_match = re.search(rf'"{re.escape(locale)}":\s*\{{(.*?)\n  \}},', src, re.DOTALL)
            assert block_match, f"Missing locale block for {locale}"
            pairs = re.findall(r'"([^"]+)":\s*\n?\s*"([^"]*)"', block_match.group(1))
            messages[locale] = dict(pairs)
        return messages


def test_all_locales_present_and_complete():
    messages = _extract_messages()
    assert tuple(messages.keys()) == ("en-US", "es-419", "pt-BR") or set(messages.keys()) == set(EXPECTED_LOCALES)

    base_keys = set(messages["en-US"].keys())
    assert len(base_keys) > 30
    for locale in EXPECTED_LOCALES:
        assert locale in messages
        locale_keys = set(messages[locale].keys())
        assert locale_keys == base_keys, f"Key mismatch in {locale}: {locale_keys ^ base_keys}"
        for key, value in messages[locale].items():
            assert isinstance(value, str) and value.strip(), f"Empty translation for {locale}.{key}"


def test_html_i18n_keys_exist_in_all_locales():
    html = INDEX_HTML.read_text(encoding="utf-8")
    messages = _extract_messages()
    referenced_keys = set(re.findall(r'data-i18n(?:-aria)?="([^"]+)"', html))
    assert referenced_keys, "Expected data-i18n attributes in public/index.html"

    for locale in EXPECTED_LOCALES:
        missing = referenced_keys - set(messages[locale].keys())
        assert not missing, f"Missing keys in {locale} referenced by index.html: {sorted(missing)}"

    for locale in EXPECTED_LOCALES:
        assert f'value="{locale}"' in html, f"Language selector missing option for {locale}"


def test_service_worker_precaches_i18n_module():
    sw_src = SW_JS.read_text(encoding="utf-8")
    assert '"/js/i18n.js"' in sw_src
