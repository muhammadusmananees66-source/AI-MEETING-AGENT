"""
Rate limiting via slowapi.

Uses in-memory storage by default, which is fine for a single-process dev
setup but does NOT share limits across multiple API replicas in production.
For production, set `storage_uri="redis://..."` (slowapi supports this
directly) so all replicas share one limit counter -- tracked as a follow-up,
not silently ignored.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request


def get_client_ip(request: Request) -> str:
    """Like slowapi's default `get_remote_address`, but accounts for
    running behind a reverse proxy (Render, and most other hosts, put every
    deployment behind one). `get_remote_address` alone reads
    `request.client.host`, which on a proxied deployment is the PROXY's
    internal IP, not the real visitor's -- meaning every single visitor
    would share the exact same rate-limit bucket (e.g. one shared
    5-requests-per-minute allowance for ALL users of /auth/login combined,
    not 5 each). That's almost certainly why login/register could 429
    after only a handful of attempts from ANYONE, not just one person
    retrying.

    Standard proxies set `X-Forwarded-For: <real client ip>, <proxy ip>,
    ...` -- the first entry is the original client. Fall back to the
    non-proxied address if the header isn't present (e.g. running locally).
    """
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return get_remote_address(request)


limiter = Limiter(key_func=get_client_ip)