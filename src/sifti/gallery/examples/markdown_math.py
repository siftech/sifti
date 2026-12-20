"""Markdown, with math when asked for, and amounts of money kept as money
("$5" isn't the start of an equation)."""

from sifti.dash import Markdown

TEXT = r"""
**Regard** is scored from $-1$ (against) to $1$ (for). Over a window of
$n$ documents, the mean is

$$\bar{r} = \frac{1}{n} \sum_{i=1}^{n} r_i$$

Analysts spent $5 million on the survey (a price, not math).
"""


def example():
    return Markdown(TEXT, math=True, escape_currency=True)
