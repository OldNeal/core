from pydantic import AwareDatetime, BaseModel, Field

from app.validate.api.base import AnswerBaseBody, UserDB, datetime, timedelta, Literal, BaseAPIValidate, AnswerBody, BeyonderInfo, ForButtons, Page
from app.validate.api.wiki import AnswerPathInfo

class Sequence(BaseAPIValidate):
    seq: str 
    number: int 
    path: str
    path_id: int
    ga_id: int
    emodzi: str | None = None
    custom_emodzi_id: str | None = None

class AnswerRedactSeq(AnswerBody):
    old: Sequence | None = None
    new: Sequence | None = None
    operation: Literal['up', 'down', 'add']

class TimeReplace(AnswerBaseBody):
    old_time: datetime
    new_time: datetime

class TimeRedact(TimeReplace):
    seconds: int
    operator: Literal['-', '+']

class AnswerTimeReplace(AnswerBody, TimeReplace):
    pass

class AnswerTimeRedact(AnswerBody, TimeRedact):
    pass


class MadnessInfo(AnswerBaseBody):
    stage: str | None = None
    effects: list[str] = Field(default_factory=list)
    points: int
    threshold: int | None
    daily_growth: int
    daily_bonus: int
    daily_calming: int
    meditation_price: int
    protected_until: datetime | None


class AnswerMeditation(AnswerBody):
    madness: MadnessInfo
    removed: int
    spent: int
    activity_points: int


class AnswerBeyonderInfo(AnswerBody):
    madness: MadnessInfo | None = None
    activity_points: int | None = None
    beyonder: BeyonderInfo | None = None
    points: 'Points | None' = None
    for_buttons: ForButtons | None = None

    def to_query(self, data: UserDB):
        if data:
            if data.beyonder:
                self.beyonder = BeyonderInfo(
                    path_name = data.beyonder.seq.path.god.name if data.beyonder.seq else None,
                    seq = data.beyonder.seq_number,
                    seq_name = data.beyonder.seq_name,
                    emodzi=data.beyonder.emodzi, 
                    custom_emodzi_id=data.beyonder.custom_emodzi_id
                )
        return self

class SequenceInfo(AnswerBaseBody):
    number: int
    days: int
    rsp_factor: int
    rsp: int
    total_seconds: int

class AnswerBeyonderSistemInfo(AnswerBaseBody):
    get_activity_points_limit: int
    sequences: list[SequenceInfo]

class AnswerTimeInfo(AnswerBeyonderInfo):
    next_upseq: datetime | None
    last_upseq: datetime
    total_seconds: float | None
    is_upseq: bool = True

class AnswerBeyonderList(AnswerBaseBody):
    path: AnswerPathInfo
    ga: AnswerBeyonderInfo | None = None
    beyonders: list[AnswerBeyonderInfo]
    page: Page | None = None
    count: int = 0

class Point(AnswerBaseBody):
    old: int | None = None
    new: int

class Points(AnswerBaseBody):
    study_points: Point
    activity_points: Point
    rsp: int
    study_method_action: float

class AnswerStudyMethodAction(AnswerBeyonderInfo):
    time: TimeRedact


class AdvancementSequenceInput(BaseModel):
    path_id: int = Field(gt=0)
    number: int = Field(ge=-1, le=9)


class CreateAdvancement(BaseAPIValidate):
    occurred_at: AwareDatetime
    old: AdvancementSequenceInput | None = None
    new: AdvancementSequenceInput | None = None
    note: str | None = Field(default=None, max_length=1000)


class AdvancementEntry(BaseModel):
    id: int
    user_id: int
    occurred_at: datetime
    old: Sequence | None
    new: Sequence | None
    operation: Literal['add', 'up', 'down', 'kill', 'manual']
    is_admin: bool
    manual: bool
    note: str | None


class AdvancementRestoreResult(BaseModel):
    restored: int


class AdvancementHistory(BaseModel):
    entries: list[AdvancementEntry]
    total: int


class PromotionPreview(BaseModel):
    old_seq: int
    new_seq: int
    points_before: int
    points_after: int
    growth_before: int
    growth_after: int
    calming_before: int
    calming_after: int
    threshold_before: int
    threshold_after: int
    stage_before: str | None
    stage_after: str | None
    path_changed: bool
