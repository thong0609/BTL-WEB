"""Migrations run explicitly with this service's migrator credentials."""

from commerce_backend_common.migrations import run_migrations
from commerce_notification.db import SPEC
from commerce_notification.models import Base
from commerce_notification.settings import Settings

run_migrations(Settings(), SPEC, Base.metadata)
