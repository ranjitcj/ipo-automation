"""Report gaps between cited truth and critical extracted catalogue fields."""
from pathlib import Path
import yaml

CATALOGUE = Path(__file__).resolve().parents[3] / "app/config_data/field_catalogue.yaml"

def mandatory_coverage(truth, catalogue=CATALOGUE):
    data = yaml.safe_load(Path(catalogue).read_text(encoding="utf-8"))
    required = {f["field_key"] for f in data["fields"]
                if f["criticality"] == "CRITICAL" and f["origin"] == "EXTRACTED"}
    covered = {t.field_key for t in truth} & required
    return {"required_keys": sorted(required), "covered_keys": sorted(covered),
            "missing_keys": sorted(required - covered),
            "key_coverage_percent": round(100 * len(covered) / len(required), 2) if required else None}
