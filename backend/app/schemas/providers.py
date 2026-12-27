"""What the Providers page sends, and the provider and model picked on other pages."""
from typing import Annotated, Literal

from fastapi import Depends, Query, Request
from pydantic import BaseModel

from app.core.dashboard_errors import bad_request
from app.schemas.budgets import PROVIDERS
from app.services.providers.northwind import MODES

# In an address. Left out: all providers. A name that's none of them is refused.
Provider = Literal[PROVIDERS] | None


def _beside_its_provider(
    request: Request,
    # Without a NUL, which the database can't compare.
    model: Annotated[str | None, Query(max_length=200, pattern=r"^[^\x00]*$")] = None,
) -> str | None:
    if model is not None and "provider" not in request.query_params:
        raise bad_request("model: needs a provider")
    return model


# In an address, beside the provider. It's only compared with what's saved on a try, so any name may be asked for, also
# one that's gone from the settings file.
Model = Annotated[str | None, Depends(_beside_its_provider)]


class ModeChange(BaseModel):
    mode: Literal[MODES]
