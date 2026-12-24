"""The cookie that holds a login's secret."""
from fastapi import Request, Response

# The gateway decides when a login ends, so the cookie stays as long as browsers allow: 400 days.
COOKIE_SECONDS = 400 * 24 * 60 * 60


def _cookie_name(request: Request) -> str:
    """A browser shares cookies between ports, so two copies of the gateway on one computer need two names."""
    return f"login_{request.app.state.settings.port}"


def set_login_cookie(request: Request, response: Response, cookie_secret: str) -> None:
    # HttpOnly: the page's own code can't read it. SameSite: websites elsewhere can't use it.
    # A page on another localhost port does bring it, because ports don't count: role_check.py refuses its changes.
    # Not Secure (HTTPS only), because the dashboard runs on http://localhost.
    response.set_cookie(
        _cookie_name(request), cookie_secret, max_age=COOKIE_SECONDS, httponly=True, samesite="strict"
    )


def read_login_cookie(request: Request) -> str | None:
    cookie_secret = request.cookies.get(_cookie_name(request))
    # A made-up cookie can hold a zero byte. No login's secret does, and the database can't even look for one.
    return cookie_secret and cookie_secret.replace("\x00", "")


def clear_login_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(_cookie_name(request))
