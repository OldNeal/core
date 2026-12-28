from fastapi import APIRouter, Depends, Header, Query, Request
from typing import Literal
from app.api.chat_response import ChatResponseRoute
from app.api.depends.user import IsAdmin, UserId
from app.api.depends.session import get_session
from app.exception import get_exception_codes
from app.service.question import QuestionService
from app.validate.api.question import (
    AnswerAllQuestions,
    AnswerMyQuestions,
    AnswerQuestion,
    AnswerQuestionAnswer,
    AnswerQuestionSearch,
    AnswerSimilarQuestions,
    AnswerQuestionAuthor,
    AnswerQuestionAuthorCount,
    AnswerQuestionStatistics,
    AnswerRandomQuestion,
    AnswerUserQuestionStatistics,
    AnswerQuestionLimit,
    QueryQuestionCreate,
    QueryQuestionUpdate,
)

question_router = APIRouter(prefix='/question', tags=['question'], responses=get_exception_codes(types=['question']), route_class=ChatResponseRoute)


@question_router.post('/create', response_model=AnswerQuestion)
async def question_create(
    user_id: UserId,
    query: QueryQuestionCreate,
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id, purpose_user_id=query.purpose_user_id).create_question(query)


@question_router.post('/update', response_model=AnswerQuestion)
async def question_update(
    user_id: UserId,
    query: QueryQuestionUpdate,
    is_admin: IsAdmin = False,
    session=Depends(get_session()),
):
    return await QuestionService(
        session,
        user_id=user_id,
        is_admin=is_admin,
    ).update_question(query)


@question_router.patch('/delete', response_model=dict)
async def question_delete(
    user_id: UserId,
    question_id: int = Query(),
    is_admin: IsAdmin = False,
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id, is_admin=is_admin).delete_question(question_id)


@question_router.patch('/hide', response_model=dict)
async def question_hide(
    user_id: UserId,
    question_id: int = Query(),
    is_admin: IsAdmin = False,
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id, is_admin=is_admin).hide_question(question_id)


@question_router.post('/answer', response_model=AnswerQuestionAnswer)
async def question_answer(
    request: Request,
    user_id: UserId,
    question_id: int = Query(),
    answer_id: int = Query(),
    server_id: int | None = Header(default=None, convert_underscores=False, gt=0, le=2_147_483_647),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).answer_the_question(
        question_id,
        answer_id,
        chat_id=getattr(request.state, 'chat_id', None),
        server_id=server_id,
    )


@question_router.post('/answer/incorrect', response_model=AnswerQuestionAnswer)
@question_router.post('/answer/wrong', response_model=AnswerQuestionAnswer, include_in_schema=False)
async def question_answer_incorrect(
    user_id: UserId,
    question_id: int = Query(),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).answer_the_question_incorrect(
        question_id,
    )


@question_router.post('/search', response_model=AnswerQuestionSearch, response_model_exclude_none=True)
async def question_search(
    user_id: UserId,
    value: str = Query(),
    page: int | None = Query(None, ge=0),
    per_page: int = Query(5, ge=1),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).search(value, page, per_page)


@question_router.post('/similar', response_model=AnswerSimilarQuestions)
async def question_similar(
    user_id: UserId,
    value: str = Query(),
    limit: int = Query(5, ge=1, le=100),
    min_similarity: float = Query(0.7, ge=0, le=1),
    backend: Literal['chat', 'jev'] = Query('chat', description='Модель для смыслового сравнения'),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).similar(value, limit, min_similarity, backend)


@question_router.get('/author', response_model=AnswerQuestionAuthor)
async def question_author(
    user_id: UserId,
    question_id: int = Query(gt=0),
    is_admin: IsAdmin = False,
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id, is_admin=is_admin).author(question_id)


@question_router.get('/author/count', response_model=AnswerQuestionAuthorCount)
async def question_author_count(
    user_id: UserId,
    author_user_id: int = Query(gt=0, description='Внутренний ID автора'),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).author_count(author_user_id)


@question_router.post('/list', response_model=AnswerAllQuestions, response_model_exclude_none=True)
async def question_list(
    user_id: UserId,
    page: int | None = Query(None, ge=0),
    per_page: int = Query(5, ge=1),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).list(page, per_page)

@question_router.post('/random', response_model=AnswerRandomQuestion, response_model_exclude_none=True)
async def question_random(
    user_id: UserId,
    correct_count: int = Query(1, ge=1),
    incorrect_count: int = Query(3, ge=3),
    tag: str | None = Query(None, include_in_schema=False),
    include: list[str] | None = Query(
        None,
        description='Все фрагменты должны встречаться в тегах без учёта регистра.',
    ),
    exclude: list[str] | None = Query(
        None,
        description='Любое совпадение в тегах исключает вопрос без учёта регистра.',
    ),
    session=Depends(get_session()),
):
    return await QuestionService(
        session,
        user_id=user_id,
    ).random_question(
        correct_count,
        incorrect_count,
        tag,
        include=include,
        exclude=exclude,
    )


@question_router.post('/my', response_model=AnswerMyQuestions, response_model_exclude_none=True)
async def question_my(
    user_id: UserId,
    page: int | None = Query(None, ge=0),
    per_page: int = Query(5, ge=1),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).my_questions(page, per_page)


@question_router.post('/statistics', response_model=AnswerQuestionStatistics)
async def question_statistics(
    user_id: UserId,
    question_id: int = Query(),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).statistics(question_id)


@question_router.post('/statistics/user', response_model=AnswerUserQuestionStatistics)
async def question_user_statistics(
    user_id: UserId,
    session=Depends(get_session()),
):
    return await QuestionService(
        session,
        user_id=user_id,
    ).user_answer_statistics()


@question_router.get('/limit', response_model=AnswerQuestionLimit)
async def question_limit(
    request: Request,
    user_id: UserId,
    server_id: int | None = Header(default=None, convert_underscores=False, gt=0, le=2_147_483_647),
    session=Depends(get_session()),
):
    return await QuestionService(session, user_id=user_id).get_daily_question_limit(
        chat_id=getattr(request.state, 'chat_id', None), server_id=server_id,
    )
