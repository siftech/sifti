"""Translations of interface text, per user, with English fallback.

Every user-facing string goes through tr(), keyed by its English text, so a
missing translation simply shows the English:

    tr("double-tap for more")
    tr("{count} posts · {relation}", count=214, relation=tr("reply"))
    tr_plural("{count} post", "{count} posts", count)

The locale is per request: install_locale(app.server) reads each request's
cookie (set by set_user_locale in a callback), else the browser's
Accept-Language, else English, so every tr() in a layout or callback speaks
that user's language with no arguments passed around. Elsewhere (tests,
notebooks, scripts): `with use_locale("ja"): ...`.

Catalogs ship with sifti (sifti/locales/*.json) and with domain packages
that register their own (register_catalogs); apps add or override
strings with register_translations("es", {...}). Locales fall back along
a chain: "es-MX" -> "es" -> English; Chinese by script ("zh-TW" ->
"zh-Hant"). Numbers and dates follow the locale too (format_number,
format_date, plotly_separators).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from importlib import resources
from typing import Any

logger = logging.getLogger("sifti.i18n")

ENGLISH = "en"
# Locales with catalogs shipped in sifti/locales.
SHIPPED = ("es", "zh-Hans", "zh-Hant", "ja")
DEFAULT_COOKIE = "sifti_locale"

# Chinese regions by script: readers differ by script, not region.
_CHINESE_SCRIPTS = {
    "cn": "zh-Hans",
    "sg": "zh-Hans",
    "my": "zh-Hans",
    "hans": "zh-Hans",
    "tw": "zh-Hant",
    "hk": "zh-Hant",
    "mo": "zh-Hant",
    "hant": "zh-Hant",
}

# Plural categories: languages that inflect for one, and those that don't.
_NO_PLURALS = {"zh", "ja", "ko"}

# Number formatting per language: (thousands separator, decimal mark, the
# fewest digits before grouping starts: Spanish writes 1234 but 12.345).
_NUMBERS = {
    "en": (",", ".", 4),
    "es": (".", ",", 5),
    "zh": (",", ".", 4),
    "ja": (",", ".", 4),
}

# Dates per language: a date, and a date with a time.
_DATES = {
    "en": ("{year:04d}-{month:02d}-{day:02d}", "{date} {hour:02d}:{minute:02d}"),
    "es": ("{day:02d}/{month:02d}/{year:04d}", "{date} {hour:02d}:{minute:02d}"),
    "zh": ("{year}年{month}月{day}日", "{date} {hour:02d}:{minute:02d}"),
    "ja": ("{year}年{month}月{day}日", "{date} {hour:02d}:{minute:02d}"),
}

_current: ContextVar[str | None] = ContextVar("sifti_locale", default=None)
_default = ENGLISH
# Packages shipping catalogs (in package/locales/<locale>.json), in the order
# registered: sifti's own first, then domains' (register_catalogs).
_sources: list[str] = ["sifti"]
_shipped_catalogs: dict[str, dict[str, Any]] = {}  # locale -> merged, as read
_loaded: set[str] = set()  # locales whose shipped catalogs have been read
_registered: dict[str, dict[str, Any]] = {}  # locale -> the app's own: they win
_reporting = False
_missing: set[tuple[str, str]] = set()


# ---------------------------------------------------------------- locales


def normalize_locale(code: str | None) -> str:
    """A locale in sifti's form: "es-MX" stays "es-MX", "ES_mx" becomes it;
    Chinese becomes its script, "zh-TW" -> "zh-Hant", "zh" -> "zh-Hans";
    nothing becomes English."""
    if not code or not str(code).strip():
        return ENGLISH
    parts = str(code).strip().replace("_", "-").split("-")
    language = parts[0].lower()
    if language == "zh":
        for part in parts[1:]:
            script = _CHINESE_SCRIPTS.get(part.lower())
            if script:
                return script
        return "zh-Hans"
    if len(parts) > 1 and parts[1]:
        region = parts[1].upper() if len(parts[1]) == 2 else parts[1].title()
        return f"{language}-{region}"
    return language


def fallback_chain(locale: str | None) -> list[str]:
    """Where a locale looks for translations, in order: "es-MX" -> ["es-MX",
    "es", "en"]. Traditional Chinese falls back to English, not Simplified."""
    normalized = normalize_locale(locale)
    chain = [normalized]
    language = normalized.split("-")[0]
    if language != normalized and language != "zh":
        chain.append(language)
    if ENGLISH not in chain:
        chain.append(ENGLISH)
    return chain


def current_locale() -> str:
    """This request's locale (or use_locale's), else the default."""
    return _current.get() or _default


def set_default_locale(code: str) -> None:
    """The locale where no request or use_locale has set one (English, unless
    changed): for an app with one language, or a notebook."""
    global _default
    _default = normalize_locale(code)


@contextmanager
def use_locale(code: str | None) -> Iterator[str]:
    """Translate in `code` inside the block, wherever there's no request to
    say: tests, notebooks, scripts, background jobs."""
    token = _current.set(normalize_locale(code))
    try:
        yield _current.get()
    finally:
        _current.reset(token)


# ---------------------------------------------------------------- messages


def register_translations(code: str, messages: Mapping[str, Any]) -> None:
    """Add or override translations for a locale: {English: translation}, or
    {English singular: {"one": ..., "other": ...}} for tr_plural. An app's
    own charts register their strings this way; registering a shipped
    string's English rewords it. These always win over shipped catalogs."""
    _registered.setdefault(normalize_locale(code), {}).update(messages)


def register_catalogs(package: str) -> None:
    """Ship translations with a package: its locales/<locale>.json files
    (like sifti's), read along with every other registered package's. A
    domain library registers its own vocabulary this way, once, when it
    loads; the order packages load in never loses translations."""
    if package not in _sources:
        _sources.append(package)
        _loaded.clear()  # read them again, with this package's too
        _shipped_catalogs.clear()


def tr(message: str, **values: Any) -> str:
    """`message` (English, which is also the key) in the current locale,
    with {placeholders} filled in: numbers formatted for the locale. Without
    a translation anywhere along the chain, the English."""
    translation = _lookup(message)
    text = translation if isinstance(translation, str) else message
    return _filled(text, values)


def tr_plural(
    singular: str,
    plural: str,
    count: int | float,
    **values: Any,
) -> str:
    """The form for `count` in the current locale: "{count} post" or
    "{count} posts" in English; a catalog entry for `singular` gives each
    language's own forms, {"one": ..., "other": ...} (Chinese and Japanese
    need only "other"). count is available as {count}."""
    translation = _lookup(singular)
    category = _plural_category(count)
    if isinstance(translation, Mapping):
        text = translation.get(category) or translation.get("other") or plural
    else:
        text = singular if category == "one" else plural
    return _filled(text, {"count": count, **values})


def report_missing(enabled: bool = True) -> None:
    """Note each message looked up without a translation in the current
    locale (logged once each, and listed by missing_translations): for
    seeing what needs translating as new charts appear."""
    global _reporting
    _reporting = enabled


def missing_translations() -> list[tuple[str, str]]:
    """(locale, English message) pairs looked up without a translation,
    while report_missing was on."""
    return sorted(_missing)


def catalog(code: str) -> dict[str, Any]:
    """A locale's translations: every registered package's shipped ones,
    then the app's own (which win)."""
    locale = normalize_locale(code)
    _shipped(locale)
    return {**_shipped_catalogs.get(locale, {}), **_registered.get(locale, {})}


# ------------------------------------------------------- numbers and dates


def format_number(value: int | float, decimals: int | None = None) -> str:
    """A number in the current locale's form: 12,345.6 in English, 12.345,6
    in Spanish (which leaves 1234 ungrouped). decimals: places to show
    (default: whole numbers as they are, others to two places, trimmed)."""
    thousands, decimal_mark, grouping_from = _NUMBERS.get(
        _language(),
        _NUMBERS[ENGLISH],
    )
    trim = decimals is None  # the default: trailing zeros go (3.5, not 3.50)
    if decimals is None:
        decimals = 0 if float(value).is_integer() else 2
    text = f"{abs(value):.{decimals}f}"
    whole, _, fraction = text.partition(".")
    if trim:
        fraction = fraction.rstrip("0")
    if len(whole) >= grouping_from:
        groups = []
        while len(whole) > 3:
            groups.insert(0, whole[-3:])
            whole = whole[:-3]
        whole = thousands.join([whole, *groups])
    sign = "-" if value < 0 else ""
    if fraction:
        return f"{sign}{whole}{decimal_mark}{fraction}"
    return f"{sign}{whole}"


def format_date(moment: date | datetime, *, time: bool = False) -> str:
    """A date (and, with time=True, its hour and minute) in the current
    locale's form: 2024-08-29, 29/08/2024, 2024年8月29日."""
    day_pattern, time_pattern = _DATES.get(_language(), _DATES[ENGLISH])
    text = day_pattern.format(year=moment.year, month=moment.month, day=moment.day)
    if time and isinstance(moment, datetime):
        text = time_pattern.format(
            date=text,
            hour=moment.hour,
            minute=moment.minute,
        )
    return text


def plotly_separators() -> str:
    """plotly's layout.separators for the current locale: the decimal mark,
    then the thousands separator (".," in English, ",." in Spanish)."""
    thousands, decimal_mark, _ = _NUMBERS.get(_language(), _NUMBERS[ENGLISH])
    return decimal_mark + thousands


# ------------------------------------------------------- per-user locales


def locale_from_request(
    cookie_value: str | None,
    accepted: list[str] | None,
) -> str:
    """The locale for a request: its cookie (the user's choice), else the
    first browser language with translations (or English)."""
    if cookie_value:
        return normalize_locale(cookie_value)
    for code in accepted or []:
        locale = normalize_locale(code)
        if locale.split("-")[0] == ENGLISH or any(
            _supported(candidate) for candidate in fallback_chain(locale)[:-1]
        ):
            return locale
    return _default


def install_locale(server: Any, *, cookie: str = DEFAULT_COOKIE) -> None:
    """Give every request to a Dash app's server (app.server) its user's
    locale: the cookie set_user_locale writes, else the browser's
    Accept-Language, else the default. Set before each request (layouts and
    callbacks alike) and cleared after it, so one user's language never
    leaks into another's request on the same worker."""
    import flask

    @server.before_request
    def _set_locale() -> None:
        from .profile import LANGUAGE_PREFERENCE, saved_preference

        request = flask.request
        accepted = [code for code, _ in request.accept_languages]
        # The person's profile first (sifti.profile), then the cookie.
        chosen = saved_preference(LANGUAGE_PREFERENCE) or request.cookies.get(cookie)
        locale = locale_from_request(chosen, accepted)
        flask.g.sifti_locale_token = _current.set(locale)

    @server.teardown_request
    def _clear_locale(_error: BaseException | None) -> None:
        token = flask.g.pop("sifti_locale_token", None)
        if token is not None:
            _current.reset(token)


def set_user_locale(
    code: str,
    *,
    cookie: str = DEFAULT_COOKIE,
    max_age: int = 365 * 24 * 3600,
) -> str:
    """In a callback: remember the user's language (in their profile, when
    there is one, sifti.profile; and a cookie on this callback's response,
    read by install_locale on later requests) and use it for the rest of
    this request too. Returns the locale, normalized. Text already on the
    page keeps its language until redrawn."""
    import dash

    from .profile import LANGUAGE_PREFERENCE, set_preference

    locale = normalize_locale(code)
    set_preference(LANGUAGE_PREFERENCE, locale)  # no profile: the cookie alone
    dash.callback_context.response.set_cookie(
        cookie,
        locale,
        max_age=max_age,
        samesite="Lax",
    )
    _current.set(locale)  # this request: install_locale's teardown resets it
    return locale


# ----------------------------------------------------------------- internals


def _language() -> str:
    return current_locale().split("-")[0]


def _shipped(locale: str) -> None:
    """Read a locale's catalogs from every registered package, once (until
    another package registers)."""
    if locale in _loaded:
        return
    _loaded.add(locale)
    merged: dict[str, Any] = {}
    for package in _sources:
        try:
            shipped_file = resources.files(package).joinpath(
                "locales",
                f"{locale}.json",
            )
            text = shipped_file.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError, ModuleNotFoundError):
            continue  # this package ships nothing for it
        merged.update(json.loads(text).get("messages", {}))
    _shipped_catalogs[locale] = merged


def _supported(locale: str) -> bool:
    """A catalog ships for it, or the app registered one: a locale worth
    choosing even while its translations are incomplete."""
    _shipped(locale)
    return locale in SHIPPED or bool(
        _shipped_catalogs.get(locale) or _registered.get(locale),
    )


def _lookup(message: str) -> Any:
    """The translation along the current locale's chain, or None."""
    chain = fallback_chain(current_locale())
    for locale in chain[:-1]:  # English is the message itself
        found = _registered.get(locale, {}).get(message)  # the app's win
        if not found:
            _shipped(locale)
            found = _shipped_catalogs.get(locale, {}).get(message)
        if found:
            return found
    if _reporting and chain[0] != ENGLISH:
        key = (chain[0], message)
        if key not in _missing:
            _missing.add(key)
            logger.info("no %s translation: %r", chain[0], message)
    return None


def _plural_category(count: int | float) -> str:
    if _language() in _NO_PLURALS:
        return "other"
    return "one" if count == 1 else "other"


def _filled(text: str, values: Mapping[str, Any]) -> str:
    """Placeholders filled; numbers in the locale's form. A placeholder the
    caller didn't give stays as written rather than failing."""
    if not values:
        return text
    shown = {
        key: (
            format_number(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else value
        )
        for key, value in values.items()
    }
    try:
        return text.format_map(_Leave(shown))
    except (ValueError, IndexError):
        return text  # a translation with broken braces: show it as written


class _Leave(dict):
    """format_map values that leave unknown placeholders in place."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


# ---------------------------------------------------------------- review


def catalog_drafts(locale: str, package: str = "sifti") -> list[str]:
    """The messages in a package's catalog for `locale` still awaiting review
    by a native speaker (its "drafts" list), sorted."""
    try:
        text = (
            resources.files(package)
            .joinpath("locales", f"{locale}.json")
            .read_text(encoding="utf-8")
        )
    except (FileNotFoundError, OSError, ModuleNotFoundError):
        return []
    return sorted(json.loads(text).get("drafts", []))


def main(arguments: list[str] | None = None) -> int:
    """python -m sifti.i18n review [--list] [--package sifti]: each shipped
    language's review status, and with --list, the drafts themselves."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m sifti.i18n",
        description="The review status of a package's translation catalogs.",
    )
    parser.add_argument("action", choices=("review",))
    parser.add_argument("--package", default="sifti")
    parser.add_argument("--list", action="store_true", help="list each draft")
    options = parser.parse_args(arguments)
    for locale in SHIPPED:
        try:
            text = (
                resources.files(options.package)
                .joinpath("locales", f"{locale}.json")
                .read_text(encoding="utf-8")
            )
        except (FileNotFoundError, OSError, ModuleNotFoundError):
            continue
        messages = json.loads(text).get("messages", {})
        drafts = catalog_drafts(locale, options.package)
        reviewed = len(messages) - len(drafts)
        print(f"{locale}: {reviewed} of {len(messages)} reviewed, {len(drafts)} drafts")
        if options.list:
            for message in drafts:
                print(f"    {message!r}: {messages.get(message)!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
