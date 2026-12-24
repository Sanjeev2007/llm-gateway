"""What the Companies page sends."""
from typing import Literal

from pydantic import BaseModel

from app.services.providers.northwind import MODES


class ModeChange(BaseModel):
    mode: Literal[MODES]
