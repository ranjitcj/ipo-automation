
from alembic import command
from alembic.config import Config


def test_1_9_T1_upgrade_head_succeeds():
    config = Config("alembic.ini")

    command.upgrade(config, "head")

    assert True


def test_1_9_T2_downgrade_and_upgrade_repeatable():
    config = Config("alembic.ini")

    command.downgrade(config, "base")
    command.upgrade(config, "head")

    assert True
