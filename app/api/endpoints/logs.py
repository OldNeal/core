from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import FileResponse

from app.api.depends.admin import require_admin_token
from app.exception import get_exception_codes
from app.service.logs import LogsService
from app.validate.api.base import AnswerLogFileNames

logs_router = APIRouter(
    prefix='/logs',
    tags=['logs'],
    dependencies=[Depends(require_admin_token)],
    responses=get_exception_codes(types=['logs']) | {404: {'description': 'Категория или файл не найдены'}},
)


@logs_router.get(
    '/file/get/{category}/{file_name}',
    response_class=FileResponse,
    responses={200: {'content': {'text/plain': {'schema': {'type': 'string'}}}}},
)
async def logs_file_get(
    category: str = Path(description='Категория файла'),
    file_name: str = Path(description='Имя файла'),
):
    file = await LogsService().get_file_by_name(category, file_name)
    return FileResponse(file, filename=file.name, media_type='text/plain', headers={'Cache-Control': 'no-store'})


@logs_router.get('/file/names', response_model=AnswerLogFileNames)
async def logs_file_names(
    response: Response,
    mask: str | None = Query(None, description='Маска файла'),
    type: str | None = Query(None, description='Категория файла'),
):
    files = await LogsService().get_files(mask, type)
    response.headers['Cache-Control'] = 'no-store'
    return AnswerLogFileNames(names=[file.as_posix() for file in files])
