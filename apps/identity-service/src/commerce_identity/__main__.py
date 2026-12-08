"""Run this service using its validated port settings, or run a one-off command.

Without arguments this starts the service, as it always has. With ``create-admin`` it runs
the command line tool instead (see ``admin_cli``).
"""

import sys

import uvicorn

from commerce_identity.settings import Settings


def serve() -> None:
    settings = Settings()
    uvicorn.run(
        "commerce_identity.main:create_app",
        factory=True,
        host=settings.http_host,
        port=settings.http_port,
        access_log=False,
        # Never believe X-Forwarded-* from the peer: uvicorn trusts loopback by default, and
        # behind Next/Gateway everyone shares one peer address.
        proxy_headers=False,
    )


def main(argv: list[str] | None = None) -> None:
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        serve()
        return
    from commerce_identity.admin_cli import run

    sys.exit(run(arguments))


if __name__ == "__main__":
    main()
