"""What the Providers page sends, and the provider and model picked on other pages."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.budgets import PROVIDERS
from app.services.providers.northwind import MODES

# In an address. Left out: all providers. A name that's none of them is refused.
Provider = Literal[PROVIDERS] | None

# In an address, beside the provider. It's only compared with what's saved on a try, so any name may be asked for, also
# one that's gone from the settings file. Without a NUL, which the database can't compare.
Model = Annotated[str, Field(max_length=200, pattern=r"^[^\x00]*$")] | None


class ModeChange(BaseModel):
    mode: Literal[MODES]
