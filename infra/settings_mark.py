"""Makes a mark for the settings that only `pulumi up` can change in AWS."""

import hashlib
import json
from pathlib import Path

from ask_my_blog.answer import DEFAULT_MODEL
from ask_my_blog.backend import ALLOWED_ORIGINS, MODEL_TIMEOUT_SECONDS

INFRA = Path(__file__).parent


def settings_mark() -> str:
    settings = [
        (INFRA / "__main__.py").read_text(),
        (INFRA / "Pulumi.prod.yaml").read_text(),
        DEFAULT_MODEL,
        ALLOWED_ORIGINS,
        MODEL_TIMEOUT_SECONDS,
    ]
    return "settings " + hashlib.sha256(json.dumps(settings).encode()).hexdigest()


if __name__ == "__main__":
    print(settings_mark())
