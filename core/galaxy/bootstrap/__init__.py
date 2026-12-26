"""Galaxy bootstrap package.

Import from `galaxy.bootstrap.kernel` / `galaxy.bootstrap.site`
directly; this __init__ is intentionally empty to avoid a circular
import chain (bootstrap.site -> core.loader -> bootstrap.kernel).
"""
