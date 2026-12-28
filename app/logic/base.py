from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Concatenate, ParamSpec, TypeVar

from app.db.dao.models import DAO, UserDB
from app.exception.base import PermissionException, UserDontFind
from app.exception.beyonder import DontBeyonderException
from app.validate.api.base import DiscordBody, TelegramBody, AnswerUserBody
from app.logging.base import botlog
from app.validate.api.base import Page
from app.exception.base import PageDontFindError
import math
from app.redis.store import store
from app.logic.setting import UserSetting

class BaseLogic:
    user: UserDB

    def __init__(self, session, user_id: int | None = None, purpose_user_id: int | None = None, is_admin: bool = False):
        self.dao = DAO(session)
        self.user_id = user_id
        self.purpose_user_id = purpose_user_id or user_id
        self.is_admin = is_admin
        self.botlog = botlog.bind(purpose_user_id=purpose_user_id)
        self.log_kwargs = {}
        self.store = store
    
    def check_is_not_none(self, *objs):
        for obj in objs:
            if not obj is None:
                return obj

    def pagination(self, page: int | None, per_page: int, count: int):
        if page is None:
            return None
        max_page = math.ceil(count / per_page) if count > 0 else 0
        if page < 0 or page > max_page:
            raise PageDontFindError(page=page)
        return Page(number=page, max=max_page)

    async def get_user(self, purpose_user_id: int | None = None, is_raise_not_beyonder: bool = False, only_user: bool = False):
        user = await self.dao.user.query_by_user_id(
            self.check_is_not_none(purpose_user_id, self.purpose_user_id, self.user_id)
            if not only_user
            else self.user_id
        )
        if user:
            if user.beyonder:
                if user.beyonder.seq is not None:
                    await user.beyonder.seq.path.awaitable_attrs.sequence_datas
                await user.beyonder.awaitable_attrs.ga
            elif is_raise_not_beyonder:
                raise DontBeyonderException(purpose_user_id=self.purpose_user_id)
        else:
            raise UserDontFind()
        return user
    
    def check_permission(self, is_admin_value: bool = True):
        if self.is_admin != is_admin_value:
            raise PermissionException()
        return self.is_admin
    
    async def query_body(self, user_id: int | None = None):
        user = await self.get_user(user_id)
        return self.return_query_body(user)
        
    def return_query_body(self, user: UserDB):
        return AnswerUserBody(
            user_id=user.id,
            name=user.name,
            emodzi=user.emodzi,
            custom_emodzi_id=user.custom_emodzi_id,
            description=user.description,
            setting=UserSetting(user.setting).model_dump_response(),
            telegram=TelegramBody(
                tg_id=user.tg_id,
                username=user.tg_user.username,
                fullname=user.tg_user.fullname,
            ) if user.tg_user else None,
            discord=DiscordBody.model_validate(user.ds_user) if user.ds_user else None,
        )


LogicT = TypeVar('LogicT', bound=BaseLogic)
Params = ParamSpec('Params')
ResultT = TypeVar('ResultT')


def _load_user(
    method: Callable[Concatenate[LogicT, Params], Awaitable[ResultT]],
) -> Callable[Concatenate[LogicT, Params], Awaitable[ResultT]]:
    """Load the acting user before running a logic method."""

    @wraps(method)
    async def wrapper(self: LogicT, /, *args: Params.args, **kwargs: Params.kwargs) -> ResultT:
        self.user = await self.get_user(only_user=True)
        return await method(self, *args, **kwargs)

    return wrapper


def with_user(*method_names: str) -> Callable[[type[LogicT]], type[LogicT]]:
    """Load the acting user for the named methods of a logic class."""

    def decorate(cls: type[LogicT]) -> type[LogicT]:
        for name in method_names:
            setattr(cls, name, _load_user(getattr(cls, name)))
        return cls

    return decorate
