"""Translations of interface text: per-user locales with English fallback."""

import functools
import threading
from datetime import datetime

import pytest

import sifti.i18n as i18n
from sifti.i18n import (
    current_locale,
    fallback_chain,
    format_date,
    format_number,
    locale_from_request,
    normalize_locale,
    plotly_separators,
    register_translations,
    tr,
    tr_plural,
    use_locale,
)


def isolated(test):
    """Catalogs are process-wide: a test's registrations are undone after it
    (a decorator rather than a fixture, so any test runner honors it)."""

    @functools.wraps(test)
    def run(*args, **kwargs):
        registered = {
            code: dict(messages) for code, messages in i18n._registered.items()
        }
        sources = list(i18n._sources)
        try:
            return test(*args, **kwargs)
        finally:
            i18n._registered.clear()
            i18n._registered.update(registered)
            i18n._sources[:] = sources
            i18n._loaded.clear()  # shipped catalogs are read again as needed
            i18n._shipped_catalogs.clear()
            i18n._missing.clear()
            i18n.report_missing(False)

    return run


@isolated
def test_locales_normalize_and_fall_back_to_english():
    assert normalize_locale("es_mx") == "es-MX"
    assert normalize_locale("zh-TW") == "zh-Hant"
    assert normalize_locale("zh-HK") == "zh-Hant"
    assert normalize_locale("zh-CN") == "zh-Hans"
    assert normalize_locale("zh") == "zh-Hans"
    assert normalize_locale("zh-Hant-TW") == "zh-Hant"
    assert normalize_locale(None) == "en" and normalize_locale("") == "en"
    assert fallback_chain("es-MX") == ["es-MX", "es", "en"]
    assert fallback_chain("zh-Hant") == ["zh-Hant", "en"]  # not to Simplified


@isolated
def test_messages_translate_or_fall_back_to_their_english():
    register_translations("es", {"Not shown: {summary}": "No se muestran: {summary}"})
    assert tr("Not shown: {summary}", summary="3") == "Not shown: 3"  # English
    with use_locale("es-MX"):  # through "es"
        assert tr("Not shown: {summary}", summary="3") == "No se muestran: 3"
        assert tr("a message nobody translated") == "a message nobody translated"
    with use_locale("fr"):  # not supported: English
        assert tr("Not shown: {summary}", summary="3") == "Not shown: 3"
    assert current_locale() == "en"  # use_locale's block is over


@isolated
def test_placeholders_get_localized_numbers_and_survive_gaps():
    register_translations("es", {"{count} posts": "{count} publicaciones"})
    with use_locale("es"):
        assert tr("{count} posts", count=12345) == "12.345 publicaciones"
        assert tr("{count} posts", count=1234) == "1234 publicaciones"  # ungrouped
    assert tr("{count} posts", count=12345) == "12,345 posts"
    assert tr("{count} of {total}", count=1) == "1 of {total}"  # left, not an error


@isolated
def test_plurals_follow_each_languages_rules():
    register_translations(
        "es",
        {
            "{count} post": {
                "one": "{count} publicación",
                "other": "{count} publicaciones",
            },
        },
    )
    register_translations("ja", {"{count} post": {"other": "{count}件の投稿"}})
    assert tr_plural("{count} post", "{count} posts", 1) == "1 post"
    assert tr_plural("{count} post", "{count} posts", 2) == "2 posts"
    with use_locale("es"):
        assert tr_plural("{count} post", "{count} posts", 1) == "1 publicación"
        assert tr_plural("{count} post", "{count} posts", 3) == "3 publicaciones"
    with use_locale("ja"):  # no plural forms: always "other"
        assert tr_plural("{count} post", "{count} posts", 1) == "1件の投稿"


@isolated
def test_apps_override_and_missing_translations_are_reported():
    register_translations("es", {"reply": "respuesta"})
    register_translations("es", {"reply": "réplica"})  # the app's wording wins
    i18n.report_missing(True)
    with use_locale("es"):
        assert tr("reply") == "réplica"
        tr("a string no catalog has")
    assert ("es", "a string no catalog has") in i18n.missing_translations()
    assert ("es", "reply") not in i18n.missing_translations()


@isolated
def test_numbers_and_dates_take_the_locales_form():
    moment = datetime(2024, 8, 29, 6, 30)
    assert format_number(12345.678) == "12,345.68" and format_number(3.5) == "3.5"
    assert format_number(3.5, decimals=2) == "3.50"  # asked for: kept
    assert format_number(-1234567) == "-1,234,567"
    assert format_date(moment) == "2024-08-29"
    assert plotly_separators() == ".,"
    with use_locale("es"):
        assert format_number(12345.678) == "12.345,68"
        assert format_date(moment, time=True) == "29/08/2024 06:30"
        assert plotly_separators() == ",."
    with use_locale("zh-Hans"):
        assert format_date(moment) == "2024年8月29日"


@isolated
def test_each_thread_keeps_its_own_locale():
    register_translations("es", {"thread test": "prueba"})
    register_translations("ja", {"thread test": "テスト"})
    seen = {}
    barrier = threading.Barrier(2)

    def worker(locale):
        with use_locale(locale):
            barrier.wait()  # both inside their blocks at once
            seen[locale] = tr("thread test")

    threads = [threading.Thread(target=worker, args=(code,)) for code in ("es", "ja")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert seen == {"es": "prueba", "ja": "テスト"}


@isolated
def test_requests_choose_the_cookie_then_the_browser():
    assert locale_from_request("ja", ["es"]) == "ja"  # the user's choice wins
    assert locale_from_request(None, ["zh-TW", "en"]) == "zh-Hant"
    # The first supported one:
    assert locale_from_request(None, ["fr-FR", "es-MX"]) == "es-MX"
    assert locale_from_request(None, ["fr-FR"]) == "en"  # nothing supported
    assert locale_from_request(None, ["en-GB", "es"]) == "en-GB"


@isolated
def test_the_flask_hook_sets_each_request_and_clears_it_after():
    flask = pytest.importorskip("flask")
    register_translations("es", {"hook test": "prueba del gancho"})
    register_translations("ja", {"hook test": "フックのテスト"})
    server = flask.Flask("i18n-test")
    i18n.install_locale(server)

    @server.route("/")
    def page():
        return tr("hook test")

    client = server.test_client()
    spanish = client.get("/", headers={"Accept-Language": "es-MX,es;q=0.9"})
    assert spanish.get_data(as_text=True) == "prueba del gancho"
    client.set_cookie(i18n.DEFAULT_COOKIE, "ja")
    japanese = client.get("/", headers={"Accept-Language": "es"})
    # The cookie beats the browser:
    assert japanese.get_data(as_text=True) == "フックのテスト"
    assert current_locale() == "en"  # nothing leaked out of the requests


@isolated
def test_users_choose_their_language_in_a_callback():
    dash = pytest.importorskip("dash")
    from types import SimpleNamespace

    register_translations("ja", {"choice test": "選択のテスト"})
    cookies = {}
    response = SimpleNamespace(
        set_cookie=lambda name, value, **options: cookies.update({name: value}),
    )
    original = getattr(dash, "callback_context", None)
    dash.callback_context = SimpleNamespace(response=response)
    try:
        with use_locale("en"):  # as install_locale would, for this request
            assert i18n.set_user_locale("ja-JP") == "ja-JP"
            assert tr("choice test") == "選択のテスト"  # this request, already
        assert cookies == {i18n.DEFAULT_COOKIE: "ja-JP"}  # later requests
        assert current_locale() == "en"  # the request's end undoes it
    finally:
        dash.callback_context = original


def test_catalogs_ship_inside_the_package():
    from importlib import resources

    for code in i18n.SHIPPED:
        shipped = resources.files("sifti").joinpath("locales", f"{code}.json")
        assert shipped.is_file(), code
        assert isinstance(i18n.catalog(code), dict)


# ---------------------------------------------------------------- review


def test_drafts_list_messages_awaiting_review_in_every_catalog():
    import json
    from importlib import resources

    from sifti.i18n import SHIPPED, catalog_drafts

    for locale in SHIPPED:
        text = resources.files("sifti").joinpath("locales", f"{locale}.json")
        catalog = json.loads(text.read_text(encoding="utf-8"))
        drafts = catalog.get("drafts", [])
        assert drafts == sorted(set(drafts)), f"{locale}: drafts sorted, once each"
        unknown = set(drafts) - set(catalog["messages"])
        assert not unknown, f"{locale}: drafts that aren't messages: {unknown}"
        assert catalog_drafts(locale) == drafts
    assert catalog_drafts("xx") == []  # no catalog: nothing awaiting review


def test_the_review_report_counts_each_language():
    import contextlib
    import io

    from sifti.i18n import catalog_drafts, main

    shown = io.StringIO()
    with contextlib.redirect_stdout(shown):
        main(["review", "--list"])
    report = shown.getvalue()
    drafts = catalog_drafts("es")
    assert f"es: 0 of {len(drafts)} reviewed, {len(drafts)} drafts" in report
    assert "'Copy': 'Copiar'" in report  # with --list, each draft and its text
