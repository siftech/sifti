# Examples

Five small apps, from a single page to a FastAPI service gaining a page,
walked through in [docs/GETTING-STARTED.md](../docs/GETTING-STARTED.md).
Each runs from its own folder, as the guide says, and
`tests/test_examples.py` runs each as the guide does.

| Folder | What it shows |
|---|---|
| [`single_page`](single_page) | one page: a bar and a chart |
| [`pages`](pages) | pages linked from the bar, and a feature that's off until turned on |
| [`pages_and_api`](pages_and_api) | pages and an API sharing the app's resources and user |
| [`existing_dash`](existing_dash) | a `dash.Dash` app set up for sifti's components by hand |
| [`existing_fastapi`](existing_fastapi) | a FastAPI service with a sifti page beside its routes |

```bash
pip install "sifti[all]"
cd examples/single_page && python app.py
```
