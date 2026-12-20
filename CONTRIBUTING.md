# Contributing

Thank you for your interest in sifti.

**Issues are welcome; pull requests aren't accepted for now.** Please
[open an issue](https://github.com/siftech/sifti/issues) for a bug, a question,
or an idea. For a bug, say what you did, what you expected, what happened
instead, and which versions of sifti, Python, Dash, and Mantine Components
you're using; a few lines of code reproducing it help most.

Security problems go to private reporting instead: see [SECURITY.md](SECURITY.md).

## Working on sifti

To run sifti's checks on your own copy (to try a fix you then describe in an
issue, say):

```bash
poetry install --all-extras
poetry run poe check
```

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) describes the tests, tools, and releases.
