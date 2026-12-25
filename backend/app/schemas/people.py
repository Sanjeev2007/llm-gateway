"""What the People and Person pages send."""
from typing import Literal

from pydantic import BaseModel

from app.schemas.login import Password, Username


# A username can hold "/" or be "..", so it comes in the body and is never part of an address.
class WhichPerson(BaseModel):
    username: Username


class NewRole(WhichPerson):
    role: Literal["admin", "viewer"]


class NewPassword(WhichPerson):
    password: Password
