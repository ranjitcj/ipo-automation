"""Helper for creating a locked policy test fixture copy without mutating production YAML."""

from pathlib import Path
import yaml


PROD_POLICY_PATH = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "config_data"
    / "policy"
    / "au_bank_v1.yaml"
)


def write_locked_policy_fixture(tmp_path: Path) -> Path:
    """Write a locked copy of au_bank_v1.yaml with distinct transcriber and verifier."""

    raw = yaml.safe_load(PROD_POLICY_PATH.read_text(encoding="utf-8"))
    raw["status"] = "locked"
    raw["transcribed_by"] = "fixture_transcriber"
    raw["verified_by"] = "fixture_verifier"
    target = tmp_path / "locked_policy_fixture.yaml"
    target.write_text(
        yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return target
