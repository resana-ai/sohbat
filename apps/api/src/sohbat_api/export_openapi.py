"""Print the OpenAPI document (``python -m sohbat_api.export_openapi > apps/api/openapi.json``).

The TypeScript client of the web apps is generated from it; CI diffs it against the last release.
"""

import json
import os
import sys


def main() -> None:
    for key, value in {
        "SOHBAT_DATABASE_URL": "postgresql+asyncpg://openapi:openapi@localhost:5432/openapi",
        "SOHBAT_OIDC_ISSUER": "https://id.resana.ai",
        "SOHBAT_OIDC_JWKS_URL": "https://id.resana.ai/jwks",
        "SOHBAT_SECRET_KEY": "openapi-export-only-not-a-secret-000000",
        "SOHBAT_PLATFORM_MODE": "fake",
    }.items():
        os.environ.setdefault(key, value)
    from sohbat_api.main import create_app

    schema = create_app().openapi()
    json.dump(schema, sys.stdout, ensure_ascii=False, indent=2, sort_keys=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
