"""
Domain layer init.

This is the core of our application — the innermost layer.
Everything here is pure Python, no frameworks, no external deps.

The idea is simple: if we ever swap FastAPI for Django, or S3 for GCS,
nothing in this folder should need to change.
"""
