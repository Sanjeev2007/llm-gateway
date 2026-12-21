from app.providers.base import Provider, ProviderChunk, ProviderResult
from app.providers.northwind import NorthwindProvider


def build_providers() -> dict[str, Provider]:
    return {
        "northwind": NorthwindProvider(),
    }


__all__ = ["Provider", "ProviderChunk", "ProviderResult", "NorthwindProvider", "build_providers"]
