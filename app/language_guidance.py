"""Spelling guidance for the selected secondary translation language pair."""

from prompt_files import read_prompt

SOURCES = ('tr', 'ottoman_latin', 'ottoman_arabic', 'de', 'en', 'fr', 'ar', 'ur', 'fa')
TARGETS = ('tr', 'de', 'en', 'fr', 'ar', 'ur', 'fa')
INSTRUCTION_KEYS = tuple(
    ['spelling']
    + [f'sources/{key}' for key in SOURCES]
    + [f'targets/{key}' for key in TARGETS]
    + ['pairs/tr-ur', 'pairs/tr-ar']
)

ALIASES = {"modern_turkish": "tr", "tur": "tr", "eng": "en", "deu": "de",
           "fra": "fr", "ara": "ar", "urd": "ur", "fas": "fa"}


def language_guidance(source: str, target: str, enabled: list[str] | None = None,
                      overrides: dict[str, str] | None = None) -> str:
    source = ALIASES.get(source, source)
    target = ALIASES.get(target, target)
    hints = []
    enabled_set = set(INSTRUCTION_KEYS if enabled is None else enabled)
    overrides = overrides or {}
    keys = []
    if source in SOURCES: keys.append(f"sources/{source}")
    if target in TARGETS: keys.append(f"targets/{target}")
    if source in {"tr", "ottoman_latin", "ottoman_arabic"} and target in {"ur", "ar"}:
        keys.append(f"pairs/tr-{target}")
    if "spelling" in enabled_set: hints.append(overrides.get("spelling") or read_prompt("spelling"))
    for key in keys:
        if key in enabled_set: hints.append(overrides.get(key) or read_prompt(key))
    if not hints:
        return ""
    return "Use these language-specific reading and spelling instructions where applicable.\n" + "\n".join(hints) + "\n"
