"""Run this service using its validated port settings, or run a one-off command.

Without arguments this starts the service, as it always has. With a command name (``create-admin``,
``purge-sessions``) it runs that command line tool instead (see ``COMMANDS``).
"""

import importlib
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


COMMANDS = {
    "create-admin": "commerce_identity.admin_cli",
    "purge-sessions": "commerce_identity.purge_sessions",
}


def main(argv: list[str] | None = None) -> None:
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        serve()
        return
    module_name = COMMANDS.get(arguments[0])
    if module_name is None:
        print(
            f"Unknown command. Available: {', '.join(COMMANDS)}. "
            "Without a command the service starts.",
            file=sys.stderr,
        )
        sys.exit(2)
    sys.exit(importlib.import_module(module_name).run(arguments))


if __name__ == "__main__":
    main()
