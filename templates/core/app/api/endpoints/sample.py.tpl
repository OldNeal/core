from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.session import get_session
from app.exception.base import PageDontFindError
from app.exception.sample import SampleNotFoundError
from app.service.sample import SampleService
from app.validate.api.exception import BaseExceptionResponse
from app.validate.api.sample import AnswerSamples, SampleInfo


sample_router = APIRouter(prefix='/samples', tags=['samples'])
ReadSession = Annotated[AsyncSession, Depends(get_session(commit=False))]


@sample_router.get(
    '',
    response_model=AnswerSamples,
    responses={
        PageDontFindError.status_code: {
            'description': PageDontFindError.default_message,
            'model': BaseExceptionResponse,
        },
    },
)
async def sample_list(
    session: ReadSession,
    page: Annotated[int, Query(ge=0)] = 0,
    per_page: Annotated[int, Query(ge=1, le=100)] = 10,
) -> AnswerSamples:
    return await SampleService(session).list_samples(page, per_page)


@sample_router.get(
    '/{sample_id}',
    response_model=SampleInfo,
    responses={
        SampleNotFoundError.status_code: {
            'description': SampleNotFoundError.default_message,
            'model': BaseExceptionResponse,
        },
    },
)
async def sample_info(
    sample_id: Annotated[int, Path(gt=0)],
    session: ReadSession,
) -> SampleInfo:
    return await SampleService(session).get_sample(sample_id)
