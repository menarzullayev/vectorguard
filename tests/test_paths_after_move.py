"""Every `__file__` / `parents[n]` path in the code resolves to the folder that holds its files.

A moved module with the wrong depth still imports fine and fails late (or silently), so each path is
checked against a file it must reach.
"""

from __future__ import annotations

import pathlib

import vectorguard
from vectorguard.api.presentation import routes
from vectorguard.i18n import _LOCALES
from vectorguard.modules.commands.presentation import handlers as commands_handlers
from vectorguard.shared.infrastructure import emoji as emoji_db
from vectorguard.shared.infrastructure.db import migrate
from vectorguard.shared.presentation import help_content, privacy_content

PACKAGE = pathlib.Path(vectorguard.__file__).resolve().parent


def test_webapp_dir_holds_the_webapp() -> None:
    assert routes.WEBAPP_DIR == PACKAGE / "webapp"
    assert (routes.WEBAPP_DIR / "index.html").is_file()


def test_emoji_catalog_is_in_the_package_data_folder() -> None:
    assert emoji_db._CATALOG_FILE == PACKAGE / "data" / "emoji_packs.json"
    assert emoji_db._CATALOG_FILE.is_file()


def test_help_and_privacy_data_folder() -> None:
    assert help_content.DATA_DIR == PACKAGE / "data"
    assert (help_content.DATA_DIR / "help_commands.json").is_file()
    assert privacy_content.DATA_DIR == PACKAGE / "data"


def test_locales_folder_holds_the_message_files() -> None:
    assert _LOCALES == PACKAGE / "i18n" / "locales"
    assert any(_LOCALES.glob("*/messages.ftl"))


def test_guide_photo_is_in_the_package_assets() -> None:
    assert commands_handlers.GUIDE_PHOTO == PACKAGE / "assets" / "guard.png"
    assert commands_handlers.GUIDE_PHOTO.is_file()


def test_alembic_ini_is_at_the_repository_root() -> None:
    assert PACKAGE.parents[1] / "alembic.ini" == migrate._ALEMBIC_INI
    assert migrate._ALEMBIC_INI.is_file()
