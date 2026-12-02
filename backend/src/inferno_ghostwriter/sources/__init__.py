"""Source material: what a post is about, read from a GitHub repo, a local folder, a web page or post, pasted text or a screenshot.

Each source is read (guarded, bounded, secrets blanked), condensed into a digest by one model call, and handed to the
plan, draft and editor as a ``<source_material>`` block. See ``docs/sources.md``.

This package is deliberately empty of imports: ``writer`` imports from it and it reads pages through ``writer.pages``.
"""
