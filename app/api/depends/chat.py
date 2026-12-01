from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.validate.api.base import ChatSettingValidate


async def get_chat_settings(
    request: Request,
    chat_settings: Annotated[
        str | None,
        Header(convert_underscores=False, description='Настройки чата в формате JSON (ChatSettingValidate)'),
    ] = None,
) -> ChatSettingValidate | None:
    try:
        settings = ChatSettingValidate.model_validate_json(chat_settings) if chat_settings is not None else None
    except ValidationError as exc:
        errors = [dict(error, loc=('header', 'chat_settings', *error['loc'])) for error in exc.errors()]
        raise RequestValidationError(errors) from exc
    request.state.chat_settings = settings
    return settings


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
