"""What the Providers page sends, and the provider picked on other pages."""
from typing import Literal

from pydantic import BaseModel

from app.schemas.budgets import PROVIDERS
from app.services.providers.northwind import MODES

# In an address. Left out: all providers. A name that's none of them is refused.
Provider = Literal[PROVIDERS] | None


class ModeChange(BaseModel):
    mode: Literal[MODES]
