"""What sign-up and login are sent, and the rules for a name, an email and a password."""
import re
from typing import Annotated
import unicodedata

from pydantic import AfterValidator, BaseModel, StringConstraints, model_validator
from pydantic_core import PydanticCustomError


def _one_spelling(name: str) -> str:
    """The same letters always as the same characters, or a look-alike could pose as someone else."""
    if not name.isprintable():
        raise PydanticCustomError("invisible_character", "can't contain invisible characters")
    return unicodedata.normalize("NFC", name)  # "é" can also be typed as "e" and an accent


# Only the shape, name@company.com: stricter rules would refuse addresses that companies use internally.
# No part can take its neighbour's separator, so a long text can't make the match slow.
EMAIL_SHAPE = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")


def _looks_like_an_email(email: str) -> str:
    if not EMAIL_SHAPE.fullmatch(email):
        raise PydanticCustomError("not_an_email", "must look like name@company.com")
    return email


# Spaces around a name don't count, or "raj " could pose as "raj".
# The database can't index a very long text (254 is the longest an email address can be).
Name = StringConstraints(strip_whitespace=True, min_length=1, max_length=254)
CleanName = Annotated[str, Name, AfterValidator(_one_spelling)]
Username = CleanName
Email = Annotated[CleanName, AfterValidator(_looks_like_an_email)]
SHORTEST_PASSWORD = 8
Password = Annotated[str, StringConstraints(min_length=SHORTEST_PASSWORD)]


class SignUp(BaseModel):
    username: Username
    password: Password
    email: Email


class SignUpCheck(BaseModel):
    """One box of the sign-up form, asked about while it's typed. One at a time: never the two together."""

    username: Username | None = None
    email: Email | None = None

    @model_validator(mode="after")
    def _check_one(self):
        if (self.username is None) == (self.email is None):
            raise PydanticCustomError("not_one_box", "send a username or an email, one of the two")
        return self


class LogIn(BaseModel):
    username: str
    password: str


class ForgotPassword(BaseModel):
    email: Email


class PasswordByLink(BaseModel):
    token: str
    password: Password
