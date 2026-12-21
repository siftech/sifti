"""Galleries of components: every component, with examples working, the
code that drew them, and what each takes, as an app built with sifti and as
a static site. sifti's own:

    pip install "sifti[gallery]"
    python -m sifti.gallery          # http://localhost:8060

and any library's, from a Gallery of its own (see core):

    python -m sifti.gallery --gallery mylib.gallery:GALLERY
    python -m sifti.gallery.site all --gallery mylib.gallery:GALLERY

core.py is what a gallery is (Gallery, Entry, how examples and props are
read); catalog.py is sifti's (SIFTI); examples/ holds sifti's examples, one
file each; pages.py draws the pages; app.py is the app; site.py is the
static site (its pictures need sifti[gallery-site], Playwright).
"""

from sifti.gallery.core import SHARED, Entry, Example, Gallery, Prop, load_gallery

__all__ = ["SHARED", "Entry", "Example", "Gallery", "Prop", "load_gallery"]
