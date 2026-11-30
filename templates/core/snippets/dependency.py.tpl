from typing import Annotated

from fastapi import Depends, Header


def get_request_id(request_id: Annotated[str | None, Header()] = None) -> str | None:
    return request_id


RequestID = Annotated[str | None, Depends(get_request_id)]
