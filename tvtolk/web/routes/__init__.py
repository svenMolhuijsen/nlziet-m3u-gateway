"""HTTP routes, one module per area. Each has `register(router, ctx)`; `ctx`
carries the services and the helpers modules share. See docs/architecture.md."""

from . import live, ondemand, pages, pairing, settings

__all__ = ["live", "ondemand", "pages", "pairing", "settings"]
