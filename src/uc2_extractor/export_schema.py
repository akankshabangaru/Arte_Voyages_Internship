"""Write the client profile schema (version 1.0, frozen) as a JSON Schema file in docs/.

    python -m src.uc2_extractor.export_schema           (writes docs/uc2_profile_schema_1.0.json)

Other systems (a database, a CRM import, the API's users) can check a profile against this file
without Python. The test suite fails if the pydantic model in schema.py no longer matches the file:
any change to the profile then needs a new version number and a new file, never a silent edit.
"""

from __future__ import annotations

import json
from pathlib import Path

from .schema import ClientProfile

SCHEMA_VERSION = "1.0"
ROOT = Path(__file__).resolve().parents[2]
SCHEMA_FILE = ROOT / "docs" / f"uc2_profile_schema_{SCHEMA_VERSION}.json"


def json_schema() -> dict:
    schema = ClientProfile.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"uc2_profile_schema_{SCHEMA_VERSION}.json"
    schema["title"] = f"ClientProfile (UC 2.2 Inquiry Extractor), schema version {SCHEMA_VERSION}"
    return schema


def text() -> str:
    return json.dumps(json_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> None:
    SCHEMA_FILE.write_text(text(), encoding="utf-8")
    print(f"saved {SCHEMA_FILE}")


if __name__ == "__main__":
    main()
