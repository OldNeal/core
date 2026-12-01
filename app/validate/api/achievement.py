from typing import Literal

from pydantic import BaseModel


class AnswerMetricsRestore(BaseModel):
    status: Literal['restored', 'no_history']
