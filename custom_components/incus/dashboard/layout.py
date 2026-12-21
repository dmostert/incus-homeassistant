"""Declarative layout for the generated Incus dashboard."""

from copy import deepcopy

_LAYOUT = {
    "schema_version": 1,
    "type": "incus",
    "title": "Incus",
    "blocks": [
        {"id": "header", "title": "Incus", "icon": "mdi:server", "position": 1},
        {
            "id": "server",
            "title": "Server",
            "icon": "mdi:server",
            "position": 2,
        },
        {
            "id": "instances",
            "title": "Instances",
            "icon": "mdi:server-network",
            "position": 3,
        },
        {
            "id": "storage",
            "title": "Storage",
            "icon": "mdi:database",
            "position": 4,
        },
    ],
}


def get_dashboard_layout() -> dict:
    """Return an independent copy of the dashboard layout."""
    return deepcopy(_LAYOUT)
