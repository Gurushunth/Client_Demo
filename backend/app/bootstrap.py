"""One-shot start-up job: migrate the schema, then seed an empty database."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from . import seed
from .config import get_settings


def migrate() -> None:
    command.upgrade(Config(Path(__file__).resolve().parent.parent / "alembic.ini"), "head")


if __name__ == "__main__":
    get_settings().check_placeholders()
    migrate()
    seed.main()
