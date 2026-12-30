from fastapi import APIRouter, Depends, HTTPException, Query, Request
from typing import Annotated, Literal
from app.validate.api.base import (
    AnswerChatBody, AnswerDiscordServerBody, AnswerUserBody,
    AnswerUsersBody, QueryDiscordServerUpdate, QueryUserUpdate,
)
from app.validate.api.achievement import AnswerProfileInfo
from app.api.endpoints.action import action_router
from app.api.endpoints.beyonder import beyonder_router
from app.api.endpoints.wiki import wiki_router
from app.api.endpoints.stats import stats_router
from app.api.endpoints.activity import activity_router
from app.api.endpoints.account_link import account_link_router
from app.api.endpoints.achievement import achievement_router
from app.api.endpoints.organ import organ_router
from app.api.endpoints.newspaper import news_paper_router
from app.api.endpoints.player import player_router
from app.api.endpoints.game import game_router
from app.api.endpoints.buff import buff_router
from app.api.endpoints.item import item_router
from app.api.endpoints.shop import shop_router
from app.api.endpoints.logs import logs_router
from app.api.endpoints.llm import llm_router
from app.api.endpoints.promocode import promocode_router
from app.service.main import MainService
from app.api.chat_response import ChatResponseRoute
from app.api.depends.chat import ChatId, get_chat_id
from app.api.depends.user import IsAdmin, OptionalUserId, UserId
from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.validate.api.chat import (
    AnswerChatSetting, AnswerChatSettingValues, QueryChatSetting, QueryChatSettingDefault, QueryChatUpdate,
)
from app.validate.api.exception import BaseExceptionResponse
from app.validate.api.setting import (
    AnswerSettingGroupMetadata,
    AnswerSettingGroups,
    AnswerSettingsMetadata,
    AnswerSettingTypeMetadata,
    AnswerSettingTypes,
)
from app.validate.api.user import AnswerUserSetting, AnswerUserSettingValues, QueryUserSetting, QueryUserSettingDefault
from app.logic.setting.base import PUBLIC_SETTING_METADATA
from app.validate.logic.setting import SettingParametrMetadata

base_router = APIRouter(dependencies=[Depends(get_chat_id)])

main_router = APIRouter(prefix='', tags=['main'], responses=get_exception_codes(types=['main', 'settings']), route_class=ChatResponseRoute)

SettingTypeQuery = Annotated[
    Literal['user', 'organ', 'warehouse', 'news_paper', 'chat'],
    Query(alias='type'),
]


@main_router.get(
    '/settings',
    response_model=AnswerSettingsMetadata,
)
async def settings_metadata() -> AnswerSettingsMetadata:
    return AnswerSettingsMetadata.model_validate(PUBLIC_SETTING_METADATA)


@main_router.get(
    '/settings/types',
    response_model=AnswerSettingTypes,
)
async def setting_types() -> AnswerSettingTypes:
    return AnswerSettingTypes.model_validate({
        'types': list(PUBLIC_SETTING_METADATA['types']),
        'type_info': PUBLIC_SETTING_METADATA['type_info'],
    })


@main_router.get(
    '/settings/groups',
    response_model=AnswerSettingGroups,
)
async def setting_groups() -> AnswerSettingGroups:
    return AnswerSettingGroups.model_validate({
        'groups': list(PUBLIC_SETTING_METADATA['groups'].values()),
    })


@main_router.get(
    '/settings/type',
    response_model=AnswerSettingTypeMetadata,
)
async def setting_type_metadata(
    setting_type: SettingTypeQuery,
) -> AnswerSettingTypeMetadata:
    parametrs = PUBLIC_SETTING_METADATA['types'][setting_type]
    group_tags = {parametr['group'] for parametr in parametrs.values()}
    groups = {
        tag: metadata
        for tag, metadata in PUBLIC_SETTING_METADATA['groups'].items()
        if tag in group_tags
    }
    return AnswerSettingTypeMetadata.model_validate({
        'type': setting_type,
        'type_info': PUBLIC_SETTING_METADATA['type_info'][setting_type],
        'groups': groups,
        'parametrs': parametrs,
    })


@main_router.get(
    '/settings/name',
    response_model=SettingParametrMetadata,
    responses={404: {'model': BaseExceptionResponse}},
)
async def setting_name(
    setting_type: SettingTypeQuery,
    tag: Annotated[str, Query()],
) -> SettingParametrMetadata:
    metadata = PUBLIC_SETTING_METADATA['types'].get(setting_type, {}).get(tag)
    if metadata is None:
        raise HTTPException(status_code=404, detail='Параметр настройки не найден')
    return SettingParametrMetadata.model_validate(metadata)


@main_router.get(
    '/settings/group',
    response_model=AnswerSettingGroupMetadata,
    responses={404: {'model': BaseExceptionResponse}},
)
async def setting_group_metadata(
    tag: Annotated[str, Query()],
) -> AnswerSettingGroupMetadata:
    metadata = PUBLIC_SETTING_METADATA['groups'].get(tag)
    if metadata is None:
        raise HTTPException(status_code=404, detail='Группа настроек не найдена')
    parametrs = [
        parametr
        for settings in PUBLIC_SETTING_METADATA['types'].values()
        for parametr in settings.values()
        if parametr['group'] == tag
    ]
    return AnswerSettingGroupMetadata.model_validate({**metadata, 'parametrs': parametrs})


user_router = APIRouter(prefix='/user', tags=['user'], responses=get_exception_codes(types=['setting']), route_class=ChatResponseRoute)

@user_router.post('/settings', response_model=AnswerUserSetting)
async def user_settings(user_id: UserId, session=Depends(get_session())):
    return await MainService(session, user_id).settings()

@user_router.post('/settings/values', response_model=AnswerUserSettingValues)
async def user_settings_values(user_id: UserId, session=Depends(get_session())):
    return await MainService(session, user_id).settings_values()

@user_router.patch('/settings/redact', response_model=AnswerUserSetting)
async def user_settings_redact(user_id: UserId, query: QueryUserSetting, session=Depends(get_session())):
    return await MainService(session, user_id).settings_redact(query.parametrs)

@user_router.patch('/settings/default', response_model=AnswerUserSetting)
async def user_settings_default(user_id: UserId, query: QueryUserSettingDefault, session=Depends(get_session())):
    return await MainService(session, user_id).settings_default(query.to_default)

@main_router.get('/info', response_model=AnswerProfileInfo)
async def get_info(
                   user_id: UserId,
                   session = Depends(get_session())
                   ):
    return await MainService(session, user_id=user_id).info()

@main_router.put(
    '/user/update',
    response_model=AnswerUserBody,
    responses={409: {'model': BaseExceptionResponse}},
)
async def user_new(
                   request: Request,
                   query: QueryUserUpdate,
                   user_id: OptionalUserId = None,
                   session = Depends(get_session())
                   ):
    if query.telegram is not None:
        request.state.tg_id = query.telegram.tg_id
    return await MainService(session, user_id=user_id).update(query)

@main_router.get('/user', response_model=AnswerUserBody)
async def user_telegram(
                   user_id: OptionalUserId = None,
                   tg_id: int = Query(None),
                   session = Depends(get_session())
                   ):
    return await MainService(session, user_id=user_id).get_telegram(tg_id)

@main_router.get('/user/search', response_model=AnswerUsersBody)
async def user_search(
                   purpose_user_id: int | None = Query(None),
                   tg_id: int | None = Query(None),
                   ds_id: int | None = Query(None),
                   username: str | None = Query(None),
                   name: str | None = Query(None),
                   page: int | None = Query(None, ge=0),
                   per_page: int = Query(5, ge=1),
                   without_organ: bool = False,
                   session = Depends(get_session())
                   ):
    return await MainService(session).search_users(
        purpose_user_id, tg_id, username, name, page, per_page, ds_id=ds_id, without_organ=without_organ,
    )

@main_router.get('/user/list', response_model=AnswerUsersBody)
async def user_list(
                   page: int | None = Query(None, ge=0),
                   per_page: int = Query(5, ge=1),
                   without_organ: bool = False,
                   session = Depends(get_session())
                   ):
    return await MainService(session).list_users(page, per_page, without_organ=without_organ)

@main_router.patch('/user/delete', response_model=AnswerUserBody)
async def user_delete(
                   user_id: UserId,
                   purpose_user_id: int = Query(),
                   is_admin: IsAdmin = False,
                   session = Depends(get_session())
                   ):
    return await MainService(
        session,
        user_id=user_id,
        is_admin=is_admin,
    ).delete_user(purpose_user_id)

@main_router.put(
    '/chat/update',
    response_model=AnswerChatBody,
    responses={404: {'model': BaseExceptionResponse}, 409: {'model': BaseExceptionResponse}},
)
async def chat_update(request: Request, query: QueryChatUpdate, chat_id: ChatId, session=Depends(get_session())):
    request.state.tg_id = query.telegram.tg_id
    result = await MainService(session).update_chat(chat_id, query)
    request.state.chat_id = result.chat_id
    return result

@main_router.put('/discord/server/update', response_model=AnswerDiscordServerBody)
async def discord_server_update(query: QueryDiscordServerUpdate, session=Depends(get_session())):
    return await MainService(session).update_discord_server(query.discord)


@main_router.get('/chat', response_model=AnswerChatBody, responses={404: {'model': BaseExceptionResponse}})
async def chat_telegram(
    request: Request,
    chat_id: ChatId,
    tg_id: int | None = Query(None, ge=-(2**63), le=2**63 - 1),
    session=Depends(get_session(commit=False)),
):
    result = await MainService(session).get_chat(chat_id, tg_id)
    request.state.chat_id = result.chat_id
    return result


@main_router.delete(
    '/chat',
    responses={
        400: {'model': BaseExceptionResponse},
        404: {'model': BaseExceptionResponse},
        422: {'model': BaseExceptionResponse},
    },
)
async def chat_delete(
    request: Request,
    chat_id: ChatId,
    tg_id: int | None = Query(None, ge=-(2**63), le=2**63 - 1),
    session=Depends(get_session(), scope='function'),
) -> AnswerChatBody:
    result = await MainService(session).delete_chat(chat_id, tg_id)
    request.state.chat_id = result.chat_id
    return result


chat_settings_router = APIRouter(
    prefix='/chat/settings',
    tags=['chat'],
    responses=get_exception_codes(types=['setting']) | {404: {'model': BaseExceptionResponse}},
)


@chat_settings_router.post('', response_model=AnswerChatSetting)
async def chat_settings(chat_id: ChatId, session=Depends(get_session(commit=False))):
    return await MainService(session).chat_settings(chat_id)


@chat_settings_router.post('/values', response_model=AnswerChatSettingValues)
async def chat_settings_values(chat_id: ChatId, session=Depends(get_session(commit=False))):
    return await MainService(session).chat_settings_values(chat_id)


@chat_settings_router.patch('/redact', response_model=AnswerChatSetting)
async def chat_settings_redact(query: QueryChatSetting, chat_id: ChatId, session=Depends(get_session())):
    return await MainService(session).chat_settings_redact(chat_id, query.parametrs)


@chat_settings_router.patch('/default', response_model=AnswerChatSetting)
async def chat_settings_default(
    query: QueryChatSettingDefault,
    chat_id: ChatId,
    session=Depends(get_session()),
):
    return await MainService(session).chat_settings_default(chat_id, query.to_default)


base_router.include_router(main_router)
base_router.include_router(chat_settings_router)
base_router.include_router(user_router)
base_router.include_router(account_link_router)
base_router.include_router(activity_router)
base_router.include_router(achievement_router)
base_router.include_router(action_router)
base_router.include_router(beyonder_router)
base_router.include_router(organ_router)
base_router.include_router(player_router)
base_router.include_router(game_router)
base_router.include_router(item_router)
base_router.include_router(buff_router)
base_router.include_router(shop_router)
base_router.include_router(promocode_router)
base_router.include_router(news_paper_router)
base_router.include_router(wiki_router)
base_router.include_router(stats_router)
base_router.include_router(logs_router)
base_router.include_router(llm_router)
