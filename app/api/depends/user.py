from typing import Annotated

from fastapi import Header


UserId = Annotated[
    int, Header(convert_underscores=False, gt=0, le=2_147_483_647, description='Внутренний ID пользователя'),
]
OptionalUserId = Annotated[
    int | None, Header(convert_underscores=False, gt=0, le=2_147_483_647, description='Внутренний ID пользователя'),
]
IsAdmin = Annotated[bool, Header(convert_underscores=False, description='Режим администратора')]
