from fastapi import APIRouter, Depends, Path, Query
from app.validate.api.base import AnswerBaseInfo
from app.api.chat_response import ChatResponseRoute
from app.api.depends.user import UserId
from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.service.organ import OrganService
from app.validate.api.organ import AnswerOrganInfo, AnswerOrganGive, AnswerOrganSettingValues, AnswerAllOrganInfo, AnswerRedactRank, AnswerRedactTitul, AnswerOrganInfoDescription, AnswerOrganInfoMembers, AnswerMemberInfo, QueryOrganSetting, QueryOrganSettingDefault, AnswerOrganSetting

organ_router = APIRouter(prefix='/organ', tags=['organ'], responses=get_exception_codes(types=['organ', 'setting']), route_class=ChatResponseRoute)

@organ_router.post('/member', response_model=AnswerMemberInfo)
async def organ_member(
                       user_id: UserId,
                       purpose_user_id: int | None = Query(None, description='ID участника'),
                       session = Depends(get_session())
                       ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).member()

@organ_router.get('/search', response_model=AnswerAllOrganInfo)
async def organ_search(
                       name: str = Query(description='Имя искомой организации'), 
                       page: int | None = Query(None, ge=0, description='Номер страницы'),
                       per_page: int = Query(5, ge=1, description='Результатов на странице'),
                       session = Depends(get_session())
                       ):
    return await OrganService(session).search(name, page, per_page)
 
@organ_router.post('/info', response_model=AnswerOrganInfo)
async def organ_info(
                         user_id: UserId,
                         id: int | None = Query(None, description='ID организации'), 
                         member_user_id: int | None = Query(None, description='ID участника'),
                         session = Depends(get_session())
                         ):
    return await OrganService(session, user_id, purpose_user_id=member_user_id, organ_id=id).info()

@organ_router.post('/info/members', response_model=AnswerOrganInfoMembers)
async def organ_info_members(
                         user_id: UserId,
                         id: int | None = Query(None, description='ID организации'),
                         member_user_id: int | None = Query(None, description='ID участника'),
                         page: int | None = Query(None, ge=0, description='Номер страницы'),
                         per_page: int = Query(5, ge=1, description='Результатов на странице'),
                         session = Depends(get_session())
                         ):
    return await OrganService(
        session,
        user_id,
        purpose_user_id=member_user_id,
        organ_id=id,
    ).members(page, per_page)

@organ_router.post('/info/description', response_model=AnswerOrganInfoDescription)
async def organ_info_description(
                         user_id: UserId,
                         id: int | None = Query(None, description='ID организации'), 
                         member_user_id: int | None = Query(None, description='ID участника'),
                         session = Depends(get_session())
                         ):
    return await OrganService(session, user_id, purpose_user_id=member_user_id, organ_id=id).description()

@organ_router.get('/list', response_model=AnswerAllOrganInfo)
async def organ_list(
                         page: int | None = Query(None, ge=0, description='Номер страницы'),
                         per_page: int = Query(5, ge=1, description='Результатов на странице'),
                         session = Depends(get_session())
                         ):
    return await OrganService(session).list(page, per_page)

@organ_router.get('/top/members', response_model=AnswerAllOrganInfo)
async def organ_top_members(
                      page: int | None = Query(None, ge=0, description='Номер страницы'),
                      per_page: int = Query(5, ge=1, description='Результатов на странице'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session).organ_top_members(page, per_page)

@organ_router.get('/top/days', response_model=AnswerAllOrganInfo)
async def organ_top_days(
                      page: int | None = Query(None, ge=0, description='Номер страницы'),
                      per_page: int = Query(5, ge=1, description='Результатов на странице'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session).organ_top_days(page, per_page)

@organ_router.put('/login', response_model=AnswerOrganInfo)
async def organ_login(
                      user_id: UserId,
                      id: int = Query(description='ID организации'), 
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, organ_id=id).login()

@organ_router.post('/exit', response_model=AnswerOrganInfo)
async def organ_exit(
                     user_id: UserId,
                     session = Depends(get_session())
                     ):
    return await OrganService(session, user_id).exit()

@organ_router.put('/create', response_model=AnswerOrganInfo)
async def organ_create(
                       user_id: UserId,
                       name: str = Query(description='Имя новой организации'), 
                       session = Depends(get_session())
                       ):
    return await OrganService(session, user_id).create(name)


@organ_router.patch('/delete', response_model=dict)
async def organ_delete(
                      user_id: UserId,
                      id: int = Query(description='ID организации'),
                      session=Depends(get_session())
                      ):
    return await OrganService(session, user_id, organ_id=id).delete()

@organ_router.post('/settings', response_model=AnswerOrganSetting)
async def organ_settings(
                      user_id: UserId,
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id).settings()


@organ_router.post('/settings/values', response_model=AnswerOrganSettingValues)
async def organ_settings_values(
                      user_id: UserId,
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id).settings_values()

@organ_router.patch('/settings/redact', response_model=AnswerOrganSetting)
async def organ_settings_redact(
                      user_id: UserId,
                      query: QueryOrganSetting, 
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id).settings_redact(query.parametrs)


@organ_router.patch('/settings/default', response_model=AnswerOrganSetting)
async def organ_settings_default(
                      user_id: UserId,
                      query: QueryOrganSettingDefault, 
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id).settings_default(query.to_default)

@organ_router.post('/capture', response_model=AnswerOrganInfo)
async def organ_capture(
                      user_id: UserId,
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id).capture()

@organ_router.patch('/uprank', response_model=AnswerRedactRank)
async def organ_uprank(
                      user_id: UserId,
                      purpose_user_id: int = Query(description='ID пользователя'),
                      rank: int | None = Query(None, description='Новый ранг'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).uprank(rank)

@organ_router.patch('/downrank', response_model=AnswerRedactRank)
async def organ_downrank(
                      user_id: UserId,
                      purpose_user_id: int = Query(description='ID пользователя'),
                      rank: int | None = Query(None, description='Новый ранг'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).downrank(rank)

@organ_router.post('/kick', response_model=AnswerOrganInfo)
async def organ_kick(
                      user_id: UserId,
                      purpose_user_id: int = Query(description='ID пользователя'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).kick()

@organ_router.patch('/titul/redact', response_model=AnswerRedactTitul)
async def organ_titul_redact(
                      user_id: UserId,
                      purpose_user_id: int = Query(description='ID пользователя'),
                      titul: str = Query(description='Новый титул'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).titul_redact(titul)

@organ_router.post('/titul/delete', response_model=AnswerRedactTitul)
async def organ_titul_delete(
                      user_id: UserId,
                      purpose_user_id: int = Query(description='ID пользователя'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).titul_delete()

@organ_router.post('/give', response_model=AnswerOrganGive)
async def organ_give(
                      user_id: UserId,
                      purpose_user_id: int = Query(description='ID пользователя'),
                      session = Depends(get_session())
                      ):
    return await OrganService(session, user_id, purpose_user_id=purpose_user_id).give()
