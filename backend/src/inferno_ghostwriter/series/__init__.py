"""Series: posts that belong together (a progression, a recurring recipe, or chapters of a mini book).

Kept empty on purpose: ``writer.pipeline`` imports ``series.context`` lazily, and ``series.service`` imports the writer,
so importing this package must not pull either in. See ``docs/series.md``.
"""
