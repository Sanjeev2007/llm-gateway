from app.providers.base import Provider, ProviderChunk, ProviderError, ProviderResult
from app.providers.northwind import NorthwindProvider


def build_providers() -> dict[str, Provider]:
    return {
        "northwind": NorthwindProvider(),
    }


__all__ = ["NorthwindProvider", "Provider", "ProviderChunk", "ProviderError", "ProviderResult", "build_providers"]
