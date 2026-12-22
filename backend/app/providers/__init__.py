from app.providers.base import Provider
from app.providers.northwind import NorthwindProvider


def build_providers() -> dict[str, Provider]:
    return {
        "northwind": NorthwindProvider(),
    }
