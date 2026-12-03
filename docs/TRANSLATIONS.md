# Translations

Interface text (sifti's legends, empty states, findings, and chat, and the
words of domain libraries that ship their own catalogs, like psymon's) can
appear in Spanish, Simplified and Traditional Chinese, and Japanese, per user,
falling back to English for anything not translated. Data is never translated:
only the interface's words.

## In an app

```python
from sifti.i18n import install_locale, set_user_locale

app = Dash(__name__)
install_locale(app.server)  # once: every request gets its user's language


@callback(Output("page", "children"), Input("language", "value"))
def language_chosen(code):
    set_user_locale(code)  # remembered in a cookie for later requests
    return build_page()  # drawn in the new language right away
```

Each request (the layout and every callback) uses the user's cookie, else the
browser's `Accept-Language`, else English. The locale is set for that request
alone, so concurrent users each get their own, and one user's language never
leaks into another's request. Text already on the page keeps its language until
redrawn, so a language switch usually redraws the page.

Elsewhere (tests, notebooks, scripts, background jobs): `with use_locale("ja"):`.
For an app with one language: `set_default_locale("es")`.

## Locales

`es-MX` falls back to `es`, then English. Chinese is chosen by script:
`zh-CN`, `zh-SG` → `zh-Hans`; `zh-TW`, `zh-HK`, `zh-MO` → `zh-Hant` (which falls
back to English, not Simplified). Anything unsupported is English.

## Writing translatable text

Every user-facing string goes through `tr`, keyed by its English, with named
placeholders (numbers in them come out in the locale's form):

```python
from sifti.i18n import tr, tr_plural

tr("double-tap for more")
tr("{count} posts · {relation}", count=214, relation=tr("reply"))
tr_plural("{count} post", "{count} posts", count)
```

A missing translation shows the English, so new strings work immediately.

## The shipped catalogs

Spanish, Simplified and Traditional Chinese, and Japanese cover every string
sifti displays (and psymon's catalogs, every string psymon adds). They're
**drafts awaiting review by native speakers**, especially domain terms (psymon's
regard poles: opposed and advocated as rechazado/defendido, 反对/支持, 反對/支持,
反対/支持) and the findings sentences, where Spanish uses a
"subject: finding" shape ("nato: la media de puntuación es mayor que el resto")
that stays grammatical whatever fills the blanks. Reword any of them from your
app with `register_translations`, or in the catalog files themselves.

Statistical notes carrying numbers ("too few values (n = 3)") are built as data
and stay English; fixed notes ("no variation", "all neutral") translate.

### Reviewing them

Each catalog lists, under `drafts`, the messages still awaiting review by a
native speaker; today, all of them. A reviewer corrects a translation if
needed, then removes its message from `drafts`. To see where each language
stands:

```bash
python -m sifti.i18n review                    # per language: reviewed, drafts
python -m sifti.i18n review --list             # and each draft, with its text
python -m sifti.i18n review --package psymon   # another package's catalogs
```

In code, `catalog_drafts(locale, package="sifti")` gives a catalog's drafts. A
test keeps every `drafts` list sorted and limited to the catalog's messages.

psymon's `tests/test_catalogs.py` (it checks both packages' catalogs together)
confirms that every translation keeps its English key's
placeholders and that catalogs hold only strings the code uses, and reports (run
with `-s`) any strings still in English.

## Where catalogs live

Translations live with the code that shows them: sifti's catalogs
(`sifti/locales/`) hold its general interface text (legends, empty states, the
chat input, findings, test names), and psymon's (`psymon/locales/`) hold its own
vocabulary (regard poles, relations, document fields, agreement labels). psymon
registers its catalogs with sifti when it loads (`register_catalogs("psymon")`),
and each string ships in exactly one package (`tests/test_catalogs.py` checks).

## Adding translations

psymon's catalogs are `src/psymon/locales/*.json`: `{"messages": {English:
translation}}`, with plurals as `{"one": ..., "other": ...}` (Chinese and
Japanese need only `"other"`). An app adds its own charts' strings, or rewords
psymon's, at startup:

```python
register_translations("es", {
    "Claims by outlet": "Afirmaciones por medio",
    "{count} claim": {"one": "{count} afirmación", "other": "{count} afirmaciones"},
})
```

## What's covered

Everything sifti writes (and, through its own catalogs, everything psymon adds):
legends, node and group descriptions, empty states,
feed and reader text, property labels, "yes" and "no", pooled "Others",
pole and flag names on axes and labels, hover words, notes, and every findings
sentence. Numbers and dates in charts' text, chips, and listings follow the
locale too. Error messages and log lines stay English (they're for developers).

## For chart authors

- **Translate when shown, not at import.** A module-level English constant is
  read before any request has a locale: translate it where it's displayed
  (`tr(FIELD_TITLES[field])`), not where it's defined.
- **A template per sentence shape and direction.** Never build a sentence from
  translated fragments: `tr("{name} is higher", ...)` and
  `tr("{name} is lower", ...)`, not `tr("is") + tr(direction)`, since languages
  order words differently. Possessives are templates too (`tr("{name}'s",
  name=...)`).
- **Keys stay English when they're also data.** A pooled category is written
  and compared with `others_label()`, which is translated, so both sides agree
  within a request; `OTHERS_LABEL` stays the English key.
- **Plotly hover templates:** translate only the words; keep plotly's
  `%{...}` placeholders outside `tr`.

## Finding gaps

`report_missing(True)` logs each string looked up without a translation (once
each); `missing_translations()` lists them as `(locale, English)` pairs.

## Numbers and dates

`format_number(12345.6)` gives `12,345.6`, or `12.345,6` in Spanish (which
leaves four-digit numbers ungrouped); `format_date(moment)` gives `2024-08-29`,
`29/08/2024`, or `2024年8月29日`; `plotly_separators()` is the value for a
figure's `layout.separators`.
