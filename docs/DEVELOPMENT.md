# Developing sifti

For working on sifti itself: its checks, its tests, and how it's released.
(Building an app *with* sifti: [GETTING-STARTED.md](GETTING-STARTED.md).)
Pull requests aren't accepted for now ([CONTRIBUTING.md](../CONTRIBUTING.md));
this is for trying a fix to describe in an issue, and for SIFT's maintainers.

## Checks and tools

```bash
poetry install --all-extras   # sifti, every extra, and the dev tools
poetry run poe setup          # then what Poetry can't install: a headless browser
poetry run poe check          # formatting, lint, and tests: what CI runs
```

**Browser tests** (`tests/browser/`) render components in headless Chromium
and check what a person would see: a ring's number on one line, money shown
as money beside rendered math, a notification appearing, a collapsed section
opening. They need Playwright's Chromium, which `poe setup` installs (once per
machine; running it again is harmless):

```bash
poetry run poe setup
poetry run poe test-browser          # just these; `poe check` runs them too
```

Without the browser they skip, saying so. CI runs them in their own job.

**Each extra must work on its own,** though development installs them all:
`tests/test_extras.py` runs each extra's promises in a fresh Python with every
other extra's packages blocked, except those the extra's own packages depend
on (read from their installed metadata: Dash depends on Plotly, so the
`mantine` extra always brings Plotly). The extras come from `pyproject.toml`.
So a module reaching for a package its extra doesn't bring fails there. Import such packages inside the functions
that need them, and add to `PROMISES` when an extra gains something to check.

| Task | What it does |
|---|---|
| `poe format` | reformat with black, in place |
| `poe format-check` | report what black would change, without changing it |
| `poe lint` | ruff: unused and undefined names, import order, likely bugs, outdated syntax |
| `poe lint-fix` | ruff, fixing what it can (import order, mostly) |
| `poe archive` | pack the last commit as `../<repository>.zip`, to send |
| `poe test` | pytest |

CI also runs the tests with Mantine Components 2.x (see below). Tools are in
Poetry's `dev` group, so apps depending on sifti never install them.

sifti imports only the standard library and what its `pyproject.toml`
declares: `tests/test_boundary.py` fails if it imports anything else, and
`tests/test_standalone.py` imports every module with nothing else installed.

## Releases

What each release changed is in [CHANGELOG.md](../CHANGELOG.md); add to its
"Unreleased" section with each change, so a release only has to name it.

The version lives in one place, `pyproject.toml`; the package reads it from
its installed metadata (`sifti.__version__`).

```bash
poetry version minor        # 0.2.0 -> 0.3.0 (or patch, major)
# CHANGELOG.md: rename "Unreleased" to "0.3.0 (YYYY-MM-DD)", with a new,
# empty "Unreleased" above it
git commit -am "Release 0.3.0"
poetry run poe release      # format, lint, and tests, then tag v0.3.0
git push --follow-tags     # the branch and its tag: publishes to PyPI
```

Pushing a version tag runs `.github/workflows/publish.yml`: it builds the
wheel and source archive, checks the tag matches the version and the wheel
holds every file sifti needs (`tools/check_dist.py`: catalogs, map data,
stylesheet, script, license), and publishes to PyPI through PyPI's trusted
publishing, with no token stored anywhere.

`poe release` and `poe tag` also refuse to run when `CHANGELOG.md` has no
section for the version (`poe require-changelog`). `poe tag` tags the current
commit with the version alone; git refuses a tag
that already exists, so a forgotten version bump fails rather than moving a
tag. Both refuse to run with uncommitted changes (`poe require-clean`), since
the checks read the working files while the tag marks the last commit: a
clean tree makes them describe the same thing. Packages depending on sifti pin these tags.

## Mantine Components 2.x and 3.x

sifti supports both (the README says why).
To test both, run sifti's tests in two environments:

```bash
# 3.x: the project's own environment
poetry run poe test

# 2.x: a second environment, pinned below 3
python -m venv .venv-mantine2
.venv-mantine2/bin/pip install -e ".[all]" "dash-mantine-components>=2.8,<3" pytest httpx
.venv-mantine2/bin/pytest
```

Two tests check the version-specific choices against the installed Mantine
Components: that the default layout builds (with that version's notifications
component), and that React is chosen to match.
