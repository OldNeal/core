from fastapi import APIRouter, Depends, Query

from app.api.chat_response import ChatResponseRoute
from app.api.depends.user import UserId
from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.service.newspaper import NewsPaperService
from app.validate.api.newspaper import (
    AnswerAllNewsPaperInfo,
    AnswerNewsPaperInfo,
    AnswerNewsPaperInfoDescription,
    AnswerReaderInfo,
    AnswerNewsPaperInfoReaders,
    AnswerRedactRank,
    AnswerNewsPaperSetting,
    AnswerNewsPaperSettingValues,
    AnswerNewsPaperGive,
    QueryNewsPaperSetting,
    QueryNewsPaperSettingDefault,
)

news_paper_router = APIRouter(
    route_class=ChatResponseRoute,
    prefix="/newspaper",
    tags=["newspaper"],
    responses=get_exception_codes(types=["newspaper", "setting"]),
)

@news_paper_router.get("/search", response_model=AnswerAllNewsPaperInfo)
async def news_paper_search(
    name: str = Query(description="Название газеты"),
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session()),
):
    return await NewsPaperService(session).search(name, page, per_page)


@news_paper_router.post("/all", response_model=AnswerAllNewsPaperInfo)
async def news_paper_all(
    user_id: UserId,
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id).all(page, per_page)

@news_paper_router.post("/list", response_model=AnswerAllNewsPaperInfo)
async def news_paper_list(
    user_id: UserId,
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id).news_papers(page, per_page)

@news_paper_router.post("/editors", response_model=AnswerAllNewsPaperInfo)
async def news_paper_list_where_editor(
    user_id: UserId,
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id).news_papers_where_editor(page, per_page)

@news_paper_router.post("/for_subscribe", response_model=AnswerAllNewsPaperInfo)
async def news_paper_for_subscribe(
    user_id: UserId,
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id).news_papers_for_subscribe(page, per_page)

@news_paper_router.post("/info", response_model=AnswerNewsPaperInfo)
async def news_paper_info(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id, news_paper_id=id).info()

@news_paper_router.post("/info/description", response_model=AnswerNewsPaperInfoDescription)
async def news_paper_info_description(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session = Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).description()


@news_paper_router.post("/readers", response_model=AnswerNewsPaperInfoReaders)
async def news_paper_readers(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id, news_paper_id=id).readers(page, per_page)

@news_paper_router.post("/reader", response_model=AnswerReaderInfo)
async def news_paper_reader(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    purpose_user_id: int | None = Query(None, description="ID читателя"),
    session = Depends(get_session())
):
    return await NewsPaperService(
        session,
        user_id,
        purpose_user_id=purpose_user_id,
        news_paper_id=id,
    ).reader()


@news_paper_router.put("/create", response_model=AnswerNewsPaperInfo)
async def news_paper_create(
    user_id: UserId,
    name: str = Query(description="Название новой газеты"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id).create(name)


@news_paper_router.patch("/delete", response_model=dict)
async def news_paper_delete(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session=Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).delete()


@news_paper_router.put("/subscribe", response_model=AnswerNewsPaperInfo)
async def news_paper_subscribe(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id, news_paper_id=id).subscribe()


@news_paper_router.patch("/unsubscribe", response_model=AnswerNewsPaperInfo)
async def news_paper_unsubscribe(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id, news_paper_id=id).unsubscribe()


@news_paper_router.post("/notify", response_model=AnswerNewsPaperInfoReaders)
async def news_paper_notify(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    page: int | None = Query(None, ge=0, description="Номер страницы"),
    per_page: int = Query(5, ge=1, description="Результатов на странице"),
    session = Depends(get_session(), scope='function')
):
    return await NewsPaperService(session, user_id, news_paper_id=id).notify(page, per_page)


@news_paper_router.patch("/editor/make", response_model=AnswerRedactRank)
async def news_paper_make_editor(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    purpose_user_id: int = Query(description="ID пользователя"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id, purpose_user_id=purpose_user_id, news_paper_id=id).make_editor()


@news_paper_router.patch("/editor/fire", response_model=AnswerRedactRank)
async def news_paper_fire_editor(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    purpose_user_id: int = Query(description="ID пользователя"),
    session = Depends(get_session())
):
    return await NewsPaperService(session, user_id, purpose_user_id=purpose_user_id, news_paper_id=id).fire_editor()

@news_paper_router.post("/capture", response_model=AnswerNewsPaperInfo)
async def news_paper_capture(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session=Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).capture()


@news_paper_router.post("/give", response_model=AnswerNewsPaperGive)
async def news_paper_give(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    purpose_user_id: int = Query(description="ID пользователя"),
    session=Depends(get_session()),
):
    return await NewsPaperService(
        session,
        user_id,
        purpose_user_id=purpose_user_id,
        news_paper_id=id,
    ).give()


@news_paper_router.post("/settings", response_model=AnswerNewsPaperSetting)
async def news_paper_settings(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session=Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).settings()


@news_paper_router.post("/settings/values", response_model=AnswerNewsPaperSettingValues)
async def news_paper_settings_values(
    user_id: UserId,
    id: int = Query(description="ID газеты"),
    session=Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).settings_values()


@news_paper_router.patch("/settings/redact", response_model=AnswerNewsPaperSetting)
async def news_paper_settings_redact(
    user_id: UserId,
    query: QueryNewsPaperSetting,
    id: int = Query(description="ID газеты"),
    session=Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).settings_redact(query.parametrs)


@news_paper_router.patch("/settings/default", response_model=AnswerNewsPaperSetting)
async def news_paper_settings_default(
    user_id: UserId,
    query: QueryNewsPaperSettingDefault,
    id: int = Query(description="ID газеты"),
    session=Depends(get_session()),
):
    return await NewsPaperService(session, user_id, news_paper_id=id).settings_default(query.to_default)
