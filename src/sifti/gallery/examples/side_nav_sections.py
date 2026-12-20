"""Links down the side of a page, in sections; the page showing is marked
(this gallery's own navigation is one)."""

from sifti.shell import SideNav


def example():
    return SideNav(
        [
            ("Corpus", [("Overview", "/"), ("Documents", "/components/side-nav")]),
            ("Claims", [("Drift", "/drift"), ("Agreement", "/agreement")]),
        ],
        width=220,
    )
