"""What is sent about gateway keys: which one to cancel, and the search by a part of one."""
from typing import Annotated

from pydantic import BaseModel, StringConstraints


class WhichKey(BaseModel):
    key_id: int


class KeySearch(BaseModel):
    part: Annotated[str, StringConstraints(strip_whitespace=True)]
