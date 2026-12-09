"""Data files kept in src/vectorguard/data resolve from their new modules after the bot move."""

import json
from pathlib import Path

from vectorguard.modules.admin_ux.presentation import handlers as admin_ux
from vectorguard.shared.presentation import help_content, privacy_content

DATA = Path(privacy_content.DATA_DIR)


def test_data_dir_is_the_package_data_folder() -> None:
    assert DATA.name == "data"
    assert DATA.parent.name == "vectorguard"
    assert DATA.is_dir()


def test_help_and_privacy_files_exist_and_parse() -> None:
    for path in (help_content._CMDS_FILE, privacy_content._DATA_FILE, privacy_content._TG_FILE):
        assert path.is_file(), path
        assert json.loads(path.read_text(encoding="utf-8")) is not None


def test_admin_ux_reads_the_telegraph_policy_from_the_same_folder() -> None:
    assert admin_ux.pc is privacy_content
    assert privacy_content.DATA_DIR / "policy_telegraph.json" == privacy_content._TG_FILE
    assert privacy_content._TG_FILE.is_file()
