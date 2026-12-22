from typing import Annotated

from fastapi import Path

# Path ids must fit in a PostgreSQL BIGINT.
Id = Annotated[int, Path(ge=1, le=2**63 - 1)]
