from typing import Annotated

from fastapi import Depends, Header, Request


def get_chat_id(
    request: Request,
    chat_id: Annotated[
        int | None,
        Header(convert_underscores=False, gt=0, le=2_147_483_647, description='Внутренний ID чата (ChatDB.id)'),
    ] = None,
) -> int | None:
    request.state.chat_id = chat_id
    return chat_id


ChatId = Annotated[int | None, Depends(get_chat_id)]
