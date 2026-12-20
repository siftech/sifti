# Setting up an app

Everything an app built on sifti decides once, at startup, in one place.
Each setting is app-wide, so make them **before building any layout**: a
component reads the defaults when it's created.

```python
from sifti.attachments import configure_attachments
from sifti.dash import configure_markdown
from sifti.i18n import register_catalogs, set_default_locale
from sifti.notifications import register_kind
from sifti.poles import register_poles
from sifti.server import create_server, mount_dash, run
from sifti.theme import set_default_theme, theme_named

# 1. App-wide choices: only the ones the app needs.
configure_markdown(math=True, escape_currency=True)    # LaTeX in Markdown
register_catalogs("myapp")                             # the app's translations
register_poles({"risk": ("safe", "risky")})            # a domain's axes
register_kind("success", auto_close=2000)              # notification timing
configure_attachments(scope=current_user_id)           # attachments per user
set_default_theme(theme_named("dark"))                 # the starting theme

# 2. The server and the Dash app, which set up the rest themselves.
server = create_server("My app", settings)
app = mount_dash(server, "/", settings)

# 3. Run.
if __name__ == "__main__":
    run(server, settings)
```

## What `sifti.server` does for you

`mount_dash` (see [SERVER.md](SERVER.md)) sets these up, so apps using it
needn't:

- **Per-user translations:** each request gets its user's language (the
  cookie `set_user_locale` writes, else the browser's), with `locale=True`, the
  default (`sifti.i18n.install_locale`).
- **Per-user themes:** each request is drawn in the theme its user chose
  (`ThemeChooser`, kept in a cookie), else the app's default, with
  `themes=True`, the default (`sifti.theme.install_theme`); Mantine's own
  controls follow that theme's light or dark scheme.
- **Attachments:** the store (`<cache_dir>/attachments`) and the key records
  are signed with (the app's secret key); `configure_attachments` adds what it
  can't know, such as a per-user `scope`, in either order.
- **Users:** each request gets its user (`sifti.users.current_user()`), from
  the settings' `user_name` (one user) or `user_header` (behind a trusted
  proxy); `logout_url` gives `UserMenu` its Sign out item.
- **Profiles:** each person's preferences kept between visits
  (`sifti.profile`), a signed-in user's or, with nobody signed in, the
  browser's own; in the SQLite file the settings' `profile_path` names (set
  it: without one they're in memory, lost on restart), found in `data_dir`
  when relative (a folder outside the source tree, say; else the app's
  root).
- **Notifications:** its default layout includes the notification center, with
  the id `notify` sends to. A layout of your own needs `NotificationCenter()`.
- **Mantine's React version,** chosen to match the installed Mantine
  Components (`react_version="auto"`).

Apps not using `sifti.server` set these themselves: `install_locale(app.server)`,
`install_theme(app.server)` (and `forceColorScheme` on their own
`MantineProvider`), `sifti.install(app)` for sifti's own callbacks,
`install_user(app.server, resolver)` and `configure_users(logout_url=...)`,
`install_profile(app.server, store=...)` (after `install_user`, before
`install_locale` and `install_theme`),
`configure_attachments(store=..., secret_key=...)`, and a `NotificationCenter()`
in the layout. `sifti.check.check_app(app)` says which of these an app
still lacks ([GETTING-STARTED.md](GETTING-STARTED.md#making-an-app-ready-for-sifti)).

## The settings

| Setting | Default | Set it when |
|---|---|---|
| `configure_markdown(math=, escape_currency=)` (`sifti.dash`) | both off | the app's text includes formulas (LaTeX); add `escape_currency=True` when it also includes amounts of money. See [Markdown and math](COMPONENTS.md#markdown-and-math) |
| `register_catalogs(package)` (`sifti.i18n`) | sifti's own catalogs | the app (or a library of yours) ships translations, as `locales/<code>.json` files in its package |
| `register_translations(code, messages)` (`sifti.i18n`) | none | adding or overriding a few translations in code |
| `set_default_locale(code)` (`sifti.i18n`) | English | the app has one language, or where no request says (scripts, notebooks) |
| `register_poles(axes)` (`sifti.poles`) | none (a domain library registers its own) | the app has its own domain axes, `{axis: (negative pole, positive pole)}` |
| `register_colors({name: (light, dark)})` (`sifti.named_colors`) | none | the app has a palette of its own (states, kinds, roles): one place for its colors, light and dark, read by its CSS (`var(--sifti-color-<name>)`), its components (`color_variable(name)`), and its charts (`color_named(name)`) |
| `register_kind(name, color=, icon=, auto_close=, loading=)` (`sifti.notifications`) | success, info, warning, error, progress | changing how a kind of notification looks or how long it stays, or adding a kind |
| `configure_attachments(store=, secret_key=, max_size=, scope=)` (`sifti.attachments`) | set by `mount_dash` | scoping attachments per user, a different store, or a different size limit (25 MB by default) |
| `set_default_theme(theme)`, `register_theme(name, theme)` (`sifti.theme`) | the light theme; light and dark registered | the app starts dark, or offers themes of its own (each user chooses among the registered ones with `ThemeChooser`; importing `sifti.presets` registers two more) |

Each changes only what it's given, so calling one twice, or from different
modules, is safe. Settings for a single chart or block rather than the app
(`use_theme`, `use_locale`, `use_concept_colors`, `set_interactive`) are
described with the features they belong to.

## When something doesn't show

- **Notifications don't appear:** the layout has no `NotificationCenter()`
  (a layout of your own, without `mount_dash`'s default), or `notify` was given
  a different `container`.
- **Formulas show as raw text:** math is off; `configure_markdown(math=True)`,
  or `math=True` where the Markdown is drawn. Settings made after a component
  is created don't reach it.
- **Amounts of money garble into a formula:** math is on without
  `escape_currency=True`, and the text has two bare dollar signs.
- **Text stays in English:** the app's catalogs aren't registered, or a string
  has no translation yet (it falls back to English, by design).
