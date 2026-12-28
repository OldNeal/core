from app.exception.base import ParametrValidationException, UserDontFind
from app.db.models.main import UserDB
from app.logic.item import ItemLogic
from datetime import UTC, datetime, timedelta
from typing import Literal
from bisect import bisect_left
from functools import partial
from collections import defaultdict

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app.exception.beyonder import AdvancementAlreadyRestored
from app.logging.beyonder import read_advancement_logs
from app.validate.api.beyonder import AdvancementRestoreResult, AnswerMeditation
from app.logic import beyonder_madness as madness
from app.logic.buff import BuffEngine
from app.logic.buff_catalog import CATALOG
from config import admins
from app.db.models.beyonder import AdvancementDB, GreatAncientDB, PathDB, PathAffinityDB, SequenceDB
from app.exception.beyonder import SeqDontExistException, UpseqError, UpseqNotComeException, ALreadyBeyonderException, PathDontEnterException, SeqBusyException, HaveActivityPointsError, MethodActionFullStudyError
from app.exception.wiki import DontSearchException
from app.validate.api.beyonder import (AnswerTimeReplace, 
                                       AnswerTimeRedact, 
                                       AnswerRedactSeq, 
                                       AnswerTimeInfo,
                                       Sequence,
                                       AnswerBeyonderList,
                                       AnswerBeyonderInfo,
                                       AnswerBody,
                                       AnswerPathInfo,
                                       AnswerStudyMethodAction,
                                       AnswerBeyonderSistemInfo,
                                       SequenceInfo,
                                       TimeRedact,
                                       Point,
                                       Points,
                                       AdvancementEntry,
                                       AdvancementHistory,
                                       AdvancementSequenceInput,
                                       CreateAdvancement)
from app.logic.seq import sequences, sequence_list
from app.logic.activity import ACTIVITY_POINTS_TAG, GET_ACTIVITY_POINTS_LIMIT_MESSAGE
from app.db.models.item import InventoryDB

class BeyonderLogic(ItemLogic):
    async def get_upseq_time(self, seq: int, ga_id: int, *, start: datetime | None = None):
        paths = await self.dao.path.neighbor_paths(ga_id) if seq == 0 else None
        return (start or datetime.now()) + self._upseq_time(seq, paths)

    def _upseq_time(self, seq: int, paths: int | None = None):
        if 10 > seq > 0:
            upseq_time = timedelta(days=sequences.get(seq).days)
        elif seq == 0 and paths is not None:
            upseq_time = timedelta(days=sequences.get(seq).days*paths)
        else:
            raise SeqDontExistException(seq=seq)
        return upseq_time

    def study_upseq_time(self, seq: int, paths: int | None = None, study_method_action: float = 0):
        return self._upseq_time(seq, paths)*float(study_method_action)/2

    def check_exist_seq(self, seq: int):
        if seq > 9 or seq < -1:
            raise SeqDontExistException(seq=seq)
        return seq

    async def info(self):
        user = await self.get_user()
        query_body = self.return_query_body(user)
        answer = AnswerBeyonderInfo(
            user=query_body, purpose=query_body, madness=madness.madness_info(user),
        ).to_query(user)
        activity_points = 0
        if user.inventory is not None:
            await user.inventory.awaitable_attrs.items
            activity_points = sum(
                item.quantity for item in user.inventory.items
                if item.sketch.tag == ACTIVITY_POINTS_TAG
            )
        answer.activity_points = activity_points
        if user.beyonder is not None and user.beyonder.seq is not None:
            paths = (
                await self.dao.path.neighbor_paths(user.beyonder.seq.path.ga_id)
                if user.beyonder.seq_number == 0
                else None
            )
            answer.points = Points(
                study_method_action=user.beyonder.study_method_action(paths),
                study_points=Point(new=user.beyonder.study_points),
                activity_points=Point(new=activity_points),
                rsp=user.beyonder.rsp(paths),
            )
        return answer

    async def meditate(self, points: int):
        if points <= 0:
            raise ParametrValidationException()
        user = await self._lock_action_user()
        return await self._apply_meditation(user, points, madness.MEDITATION_PRICE)

    async def _lock_action_user(self):
        await self.dao.achievement.lock_history_awards()
        if not await self.dao.user.lock_inventories(self.user_id):
            raise UserDontFind()
        return await self.get_user(self.user_id)

    async def _activity_stacks(self, user: UserDB):
        if not user.inventory:
            return []
        items = await user.inventory.awaitable_attrs.items
        return [item for item in items if item.sketch.tag == ACTIVITY_POINTS_TAG]

    async def _apply_meditation(self, user: UserDB, points: int, price: int):
        stacks = await self._activity_stacks(user)
        available = sum(item.quantity for item in stacks)
        removed = min(points, user.madness_points)
        spent = removed * price
        if available < spent:
            raise HaveActivityPointsError()
        await self._take_items(stacks, spent)
        async def apply_meditation_bonus(values):
            bonus = sum(int(value) for key, value in values.items() if CATALOG[key].kind == 'buff')
            extra = min(bonus, max(0, user.madness_points - removed)) if removed else 0
            return extra, list(values) if extra else []

        await user.awaitable_attrs.member
        extra = await BuffEngine(self.dao.session)._apply(
            user.id, 'meditation', apply_meditation_bonus, None, None, None,
        )
        removed += extra
        user.madness_points -= removed
        await madness.sync_stage(BuffEngine(self.dao.session), user)
        body = self.return_query_body(user)
        return AnswerMeditation(
            user=body, purpose=body, madness=madness.madness_info(user),
            removed=removed, spent=spent, activity_points=available - spent,
        )

    async def sistem_info(self):
        return AnswerBeyonderSistemInfo(
            get_activity_points_limit=GET_ACTIVITY_POINTS_LIMIT_MESSAGE,
            sequences=[
                SequenceInfo(
                    number=seq.number,
                    days=seq.days,
                    rsp_factor=seq.rsp_factor,
                    rsp=seq.rsp,
                    total_seconds=seq.total_seconds(),
                )
                for seq in sequence_list
            ],
        )

    async def drink(self, path_name: str | None = None, path_id: int | None = None, seq: int = 9):
        await self.dao.achievement.lock_history_awards()
        if seq < 9:
            self.check_permission()
        self.check_exist_seq(seq)
        user = await self.get_user(self.purpose_user_id)
        if user.beyonder:
            raise ALreadyBeyonderException(path_name=user.beyonder.path_name, purpose_user=await self.query_body())
        if path_name == None and path_id == None:
            raise PathDontEnterException()
        if path_name:
            path = await self.dao.path.query_by_name(path_name)
        else:
            path = await self.dao.path.query_by_id(path_id)
        if path == None:
            raise DontSearchException(path_name=path_name, path_id=path_id)
        if seq == 0 and await self.dao.beyonder.zero_occupied(path.id):
            raise SeqBusyException(seq=seq, path_id=path.id)
        if seq == -1 and await self.dao.beyonder.query_ga_by_ga_id(path.ga_id):
            raise SeqBusyException(seq=seq, path_id=path.id)
        new_bndr = {
            'seq':path.sequences.get(seq), 
            'user_id':user.id, 
            'last_upseq':datetime.now(), 
            'next_upseq':await self.get_upseq_time(seq, path.ga_id) if seq != -1 else None
            } 
        if seq == -1:
            new_bndr |= {
                'ga':path.ga,
                'seq':path.god, 
            }
        user.beyonder = await self.dao.beyonder.add(new_bndr)
        await self.dao.flush()
        await madness.sync_daily_effects(BuffEngine(self.dao.session), user)
        self.botlog.drink(path.name, path.id, user.beyonder.seq.number, user.beyonder.seq.id)
        answer = AnswerRedactSeq(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(user.id),
            new=Sequence(seq=user.beyonder.seq_name, number=user.beyonder.seq_number, path=path.name, path_id=path.id, ga_id=path.ga_id),
            operation='add',
        )
        await self._record_advancement(
            user.id, user.beyonder.seq, operation='add', new_ga=path.ga if seq == -1 else None,
        )
        return answer
  
    async def _path_affinity(self, old_path, new_path):
        if old_path.id == new_path.id:
            return 100
        first, second = sorted((old_path.id, new_path.id))
        percent = await self.dao.session.scalar(select(PathAffinityDB.percent).where(
            PathAffinityDB.path_id == first, PathAffinityDB.other_path_id == second,
        ))
        return percent if percent is not None else madness.path_affinity(old_path, new_path)

    async def promotion_preview(self, path_name: str | None, new_seq_number: int | None):
        user = await self.get_user(is_raise_not_beyonder=True)
        if new_seq_number is not None:
            self.check_permission()
        else:
            new_seq_number = user.beyonder.seq_number - 1
        self.check_exist_seq(new_seq_number)
        old_path = user.beyonder.seq.path
        path = await self.dao.path.query_by_name(path_name) if path_name else old_path
        if path is None:
            raise DontSearchException(path_name=path_name)
        before = madness.madness_info(user)
        changed = path.id != old_path.id
        points, bonus = madness.path_penalty(await self._path_affinity(old_path, path), new_seq_number) if changed else (0, 0)
        rule = madness.RULES[new_seq_number]
        after_points = before.points + points
        level = madness.stage_level(after_points, rule.threshold)
        return dict(
            old_seq=user.beyonder.seq_number, new_seq=new_seq_number,
            points_before=before.points, points_after=after_points,
            growth_before=before.daily_growth, growth_after=rule.growth + user.madness_bonus + bonus,
            calming_before=before.daily_calming, calming_after=rule.calming,
            threshold_before=before.threshold, threshold_after=rule.threshold,
            stage_before=before.stage, stage_after=madness.STAGES[level].name if level else None,
            path_changed=changed,
        )

    async def upseq(self, new_seq_number: int | None = None, path_name: str | None = None):
        await self.dao.achievement.lock_history_awards()
        user = await self.get_user(self.purpose_user_id, is_raise_not_beyonder=True)
        if user.beyonder.ga_id:
            raise SeqDontExistException('Вы уже ВД, дальше некуда')
        if new_seq_number is not None:
            new_seq_number = new_seq_number
            self.check_permission()
        else:
            new_seq_number = user.beyonder.seq_number - 1
        self.check_exist_seq(new_seq_number)
        await user.beyonder.awaitable_attrs.ga
        old_seq = user.beyonder.seq
        old_path = user.beyonder.seq.path
        before_madness = madness.madness_info(user)
        remaining_time = user.beyonder.upseq_date
        if remaining_time is not None and remaining_time.total_seconds() > 0 and not self.is_admin:
            raise UpseqNotComeException(remaining_time=remaining_time)
        if path_name:
            path = await self.dao.path.query_by_name(path_name)
        else:
            path = user.beyonder.seq.path
        if path == None:
            raise DontSearchException(path_name=path_name)
        if new_seq_number == 0:
            if await self.dao.beyonder.zero_occupied(path.id):
                raise SeqBusyException(seq=new_seq_number, path_id=path.id)
        if new_seq_number == -1:
            if await self.dao.beyonder.query_ga_by_ga_id(path.ga_id):
                raise SeqBusyException(seq=new_seq_number, path_id=path.id)
        if new_seq_number < 0:
            user.beyonder.ga = path.ga
            user.beyonder.next_upseq = None
            new_seq = path.god
            user.beyonder.seq = new_seq
        else:
            new_seq = path.sequences.get(new_seq_number)
            user.beyonder.seq = new_seq
            user.beyonder.next_upseq = await self.get_upseq_time(new_seq_number, path.ga_id)
        madness.on_promotion(user, old_path, path, old_seq.id, datetime.now(UTC),
                             await self._path_affinity(old_path, path), new_seq_number)
        await self.dao.flush()
        await madness.sync_rates(BuffEngine(self.dao.session), user)
        await self._madness_crossings(user, before_madness)
        user.beyonder.last_upseq = datetime.now()
        user.beyonder.study_points = 0
        await self.dao.flush()
        self.botlog.upseq(old_path.name, old_path.id, old_seq.number, old_seq.id, path.name, path.id, user.beyonder.seq.number, user.beyonder.seq.id)
        answer = AnswerRedactSeq(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(user.id),
            new=Sequence(seq=user.beyonder.seq_name, number=user.beyonder.seq_number, path=path.name, path_id=path.id, ga_id=path.ga_id),
            old=Sequence(seq=old_seq.name, number=old_seq.number, path=old_path.name, path_id=old_path.id, ga_id=old_path.ga_id),
            operation='up',
        )
        await self._record_advancement(
            user.id, new_seq, operation='up', old_seq=old_seq, new_ga=path.ga if new_seq_number == -1 else None,
        )
        return answer
    
    async def downseq(self, new_seq_number: int | None = None, path_name: str | None = None):
        self.check_permission()
        await self.dao.achievement.lock_history_awards()
        user = await self.get_user(self.purpose_user_id, is_raise_not_beyonder=True)
        if new_seq_number == None:
            new_seq_number = user.beyonder.seq_number + 1
        if not 0 <= new_seq_number <= 10:
            raise SeqDontExistException(seq=new_seq_number)
        old_seq = user.beyonder.seq
        old_ga = user.beyonder.ga
        if path_name:
            path = await self.dao.path.query_by_name(path_name)
        else:
            path = user.beyonder.seq.path
        if path == None:
            raise DontSearchException(path_name=path_name)
        if new_seq_number == 0 and await self.dao.beyonder.zero_occupied(path.id):
            raise SeqBusyException(seq=0, path_id=path.id)
        before_madness = madness.madness_info(user)
        await self._demote(user, path, new_seq_number)
        await self._madness_crossings(user, before_madness)
        return AnswerRedactSeq(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(user.id),
            new=self._advancement_sequence(user.beyonder.seq, None) if user.beyonder else None,
            old=self._advancement_sequence(old_seq, old_ga),
            operation='down',
        )

    async def _demote(self, user: UserDB, path: PathDB, new_seq_number: int, *, tick: datetime | None = None):
        old_seq = user.beyonder.seq
        old_ga = user.beyonder.ga
        old_path = old_seq.path
        old_rank = old_ga if old_ga is not None else old_seq
        new_seq = None
        if new_seq_number == 10:
            user.beyonder = None
        else:
            new_seq = path.sequences.get(new_seq_number)
            if new_seq is None:
                raise SeqDontExistException(seq=new_seq_number)
            user.beyonder.seq = new_seq
            user.beyonder.ga = None
            start = tick.astimezone().replace(tzinfo=None) if tick else datetime.now()
            user.beyonder.last_upseq = start
            user.beyonder.next_upseq = await self.get_upseq_time(new_seq_number, path.ga_id, start=start)
            user.beyonder.study_points = 0
        madness.reset_growth(user)
        await self.dao.flush()
        await madness.sync_daily_effects(BuffEngine(self.dao.session), user)
        await self._record_advancement(
            user.id, new_seq, operation='down', old_seq=old_seq, old_ga=old_ga,
            occurred_at=tick, note='Безумие' if tick else None,
        )
        self.botlog.downseq(
            old_path.name, old_path.id, old_rank.number, old_seq.id,
            path.name, path.id, new_seq_number, new_seq.id if new_seq is not None else None,
            purpose_user_id=user.id,
        )

    def _madness_notify(self, user, action, state, result=None):
        current = madness.madness_info(user) if action == 'loss' else state
        self.dao.session.info.setdefault('after_commit', []).append(partial(
            self.store.message.save_madness_notification, action, user.tg_id, user.ds_id,
            dict(user.setting), user.id, state.points, state.threshold, result,
            stage=current.stage, effects=current.effects,
        ))

    async def _madness_crossings(self, user, before):
        after = madness.madness_info(user)
        old_level = madness.stage_level(before.points, before.threshold) or 0
        if not old_level and after.stage is None:
            return 0
        level = await madness.sync_stage(BuffEngine(self.dao.session), user) or 0
        if old_level < 1 <= level:
            self._madness_notify(user, 'warning', after)
        if old_level < 2 <= level:
            self._madness_notify(user, 'threshold', after)
        return level

    async def madness_day(self, tick: datetime, check: bool):
        for user in await self.dao.beyonder.madness_players():
            before = madness.madness_info(user)
            rates = await madness.daily_rates(BuffEngine(self.dao.session), user)
            eligible = madness.apply_day(user, tick, rates)
            level = await self._madness_crossings(user, before)
            state = madness.madness_info(user)
            if before.protected_until and tick >= before.protected_until.astimezone(UTC):
                self._madness_notify(user, 'protection_end', state)
            if not (check and eligible and level == 2):
                continue
            await user.beyonder.awaitable_attrs.ga
            path = user.beyonder.seq.path
            number = user.beyonder.seq_number + 1
            if user.madness_previous_seq_id is not None:
                previous = await self.dao.sequence.find_one_or_none_by_id(user.madness_previous_seq_id)
                path, number = previous.path, previous.number
                await path.awaitable_attrs.god
            if number == 0 and await self.dao.beyonder.zero_occupied(path.id):
                number = 1
            await path.awaitable_attrs.sequence_datas
            result = 'Смертный' if number == 10 else f'{path.name}: {number} последовательность — {path.sequences[number].name}'
            await self._demote(user, path, number, tick=tick)
            self._madness_notify(user, 'loss', state, result)
            await self._madness_crossings(user, state)

    async def time_info(self, to_raise: bool = False):
        user = await self.get_user(is_raise_not_beyonder=True)
        remaining_time = user.beyonder.upseq_date
        is_upseq = True
        if user.beyonder.seq_number == 1:
            if await self.dao.beyonder.zero_occupied(user.beyonder.seq.path.id):
                is_upseq = False
        if user.beyonder.seq_number == 0:
            if await self.dao.beyonder.query_ga_by_ga_id(user.beyonder.seq.path.ga_id):
                is_upseq = False
        if to_raise and remaining_time is not None and remaining_time.total_seconds() > 0:
            raise UpseqNotComeException(remaining_time=remaining_time)
        if to_raise and is_upseq is False:
            raise SeqBusyException(seq=user.beyonder.seq_number - 1, path_id=user.beyonder.seq.path.id)
        if user.beyonder.ga_id:
            is_upseq = False
        body = await self.query_body(user.id)
        return AnswerTimeInfo(
            user=body,
            purpose=body,
            next_upseq=user.beyonder.next_upseq,
            last_upseq=user.beyonder.last_upseq,
            total_seconds=remaining_time.total_seconds() if not remaining_time is None else None,
            is_upseq=is_upseq
        ).to_query(user)
    
    async def replace_time(self, new_time: datetime):
        self.check_permission()
        user = await self.get_user(self.purpose_user_id, is_raise_not_beyonder=True)
        old_time = user.beyonder.next_upseq
        user.beyonder.next_upseq = new_time
        await self.dao.flush()
        self.botlog.time(old_time, new_time)
        return AnswerTimeReplace(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(user.id),
            old_time=old_time,
            new_time=user.beyonder.next_upseq,
        )
 
    async def edit_time(self, delta: timedelta, operator: str):
        self.check_permission()
        user = await self.get_user(self.purpose_user_id, is_raise_not_beyonder=True)
        old_time = user.beyonder.next_upseq
        match operator:
            case '-':
                user.beyonder.next_upseq -= delta
            case '+':
                user.beyonder.next_upseq += delta
        await self.dao.flush()
        self.botlog.time(old_time, user.beyonder.next_upseq)
        return AnswerTimeRedact(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(user.id),
            old_time=old_time,
            new_time=user.beyonder.next_upseq,
            seconds=delta.total_seconds(),
            operator=operator,
        )

    async def kill(self):
        if self.purpose_user_id and not self.purpose_user_id == self.user_id:
            self.check_permission()
        await self.dao.achievement.lock_history_awards()
        user = await self.get_user(self.purpose_user_id, is_raise_not_beyonder=True)
        user.madness_points = 0
        madness.reset_growth(user)
        old_beyonder = user.beyonder
        old_seq, old_ga = old_beyonder.seq, old_beyonder.ga
        user.beyonder = None
        await self.dao.flush()
        await madness.sync_daily_effects(BuffEngine(self.dao.session), user)
        await self._record_advancement(user.id, None, operation='kill', old_seq=old_seq, old_ga=old_ga)
        self.botlog.kill(old_beyonder.path_name, old_beyonder.seq.path_id, old_beyonder.seq.number, old_beyonder.seq.id)
        return AnswerBody(
            user=await self.query_body(self.user_id),
            purpose=await self.query_body(user.id),
        )

    async def list(self, path_id: int, page: int | None = None, per_page: int = 5):
        beyonders, count = await self.dao.user.get_beyonders_by_path_id_paginated(
            path_id,
            page,
            per_page,
        )
        ga = await self.dao.user.get_ga_by_path_id(path_id)
        path = await self.dao.path.query_by_id(path_id)
        return AnswerBeyonderList(
            path=AnswerPathInfo(
                group=path.group, 
                name=path.name, 
                path_id=path.id, 
                emodzi=path.emodzi, 
                custom_emodzi_id=path.custom_emodzi_id
            ),
                ga=AnswerBeyonderInfo(user=self.return_query_body(ga), purpose=self.return_query_body(ga)).to_query(ga) if ga else None,
                beyonders=[AnswerBeyonderInfo(user=self.return_query_body(bndr), purpose=self.return_query_body(bndr)).to_query(bndr) for bndr in beyonders],
                page=self.pagination(page, per_page, count),
                count=count,
            )

    async def study_method_action(self, study_points: int):
        if study_points < 0:
            raise ParametrValidationException()
        if not await self.dao.user.lock_inventories(self.user_id):
            raise UserDontFind()
        user = await self.get_user(self.user_id, is_raise_not_beyonder=True)
        if user.inventory is None:
            inventory = InventoryDB()
            user.inventory = inventory
            await self.dao.flush()
        if user.beyonder.ga_id:
            raise SeqDontExistException()
        if not user.beyonder.upseq_date or user.beyonder.upseq_date.total_seconds() <= 0:
            raise UpseqError()
        old_time = user.beyonder.next_upseq
        if study_points == 0:
            return AnswerStudyMethodAction(
            user=self.return_query_body(user),
            purpose=self.return_query_body(user),
            points=None,
            time=TimeRedact(
            old_time=old_time,
            new_time=user.beyonder.next_upseq,
            seconds=0,
            operator='-',
            )
        ).to_query(user)
        stacks = await self._activity_stacks(user)
        old_activity_points = sum(item.quantity for item in stacks)
        if old_activity_points < study_points:
            raise HaveActivityPointsError()
        paths = await self.dao.path.neighbor_paths(user.beyonder.seq.path.ga_id) if user.beyonder.seq_number == 0 else None
        old_study_points = user.beyonder.study_points
        required_study_points = max(0, user.beyonder.rsp(paths) - old_study_points)
        if study_points > required_study_points:
            raise MethodActionFullStudyError(study_points=required_study_points)
        old_precent_study = user.beyonder.precent_study_method_action(paths)
        await self._take_items(stacks, study_points)
        activity_points = old_activity_points - study_points
        user.beyonder.study_points += study_points
        user.beyonder.next_upseq -= self.study_upseq_time(
            user.beyonder.seq_number, 
            paths,
            user.beyonder.math_study_method_action(study_points, paths)
            )
        await self.dao.flush()
        self.botlog.study_method_action(
            user.beyonder.precent_study_method_action(paths) - old_precent_study,
            study_points,
            activity_points,
            stacks[0].sketch.emodzi
            )
        return AnswerStudyMethodAction(
            user=self.return_query_body(user),
            purpose=self.return_query_body(user),
            points=Points(
                study_method_action=user.beyonder.study_method_action(paths) - old_precent_study / 100,
                study_points=Point(old=old_study_points, new=study_points),
                activity_points=Point(old=old_activity_points, new=activity_points),
                rsp=user.beyonder.rsp(paths)
            ),
            time=TimeRedact(
            old_time=old_time,
            new_time=user.beyonder.next_upseq,
            seconds=int((old_time - user.beyonder.next_upseq).total_seconds()),
            operator='-',
            )
        ).to_query(user)

    async def advancement_history(self, page: int, per_page: int) -> AdvancementHistory:
        user_id = await self._advancement_user_id()
        entries, total = await self.dao.advancement.list_for_user(user_id, page, per_page)
        return AdvancementHistory(entries=[self._advancement_entry(entry) for entry in entries], total=total)

    async def restore_advancement(self) -> AdvancementRestoreResult:
        user_id = await self._advancement_user_id()
        if not await self.dao.user.claim_advancement_restore(user_id):
            raise AdvancementAlreadyRestored()

        events = await run_in_threadpool(read_advancement_logs, user_id, admins)
        existing = defaultdict(list)
        for operation, old_id, new_id, timestamp in await self.dao.advancement.existing_events(user_id):
            existing[operation, old_id, new_id].append(timestamp)
        for timestamps in existing.values():
            timestamps.sort()

        sequence_ids = {
            event[key]
            for event in events
            for key in ('old_seq_id', 'new_seq_id')
            if event[key] is not None
        }
        records = await self.dao.sequence.select_for_ids(list(sequence_ids)) if sequence_ids else []
        sequences = {sequence.id: sequence for sequence in records if sequence.path is not None}
        entries = []
        for event in events:
            key = (event['operation'], event['old_seq_id'], event['new_seq_id'])
            timestamps = existing[key]
            timestamp = event['occurred_at']
            tolerance = timedelta(seconds=5)
            position = bisect_left(timestamps, timestamp - tolerance)
            if position < len(timestamps) and timestamps[position] <= timestamp + tolerance:
                timestamps.pop(position)
                continue

            old_id, new_id = event['old_seq_id'], event['new_seq_id']
            if any(seq_id is not None and seq_id not in sequences for seq_id in (old_id, new_id)):
                continue
            event['old_ga_id'] = sequences[old_id].path.ga_id if event.pop('old_is_ga') and old_id else None
            event['new_ga_id'] = sequences[new_id].path.ga_id if event.pop('new_is_ga') and new_id else None
            entries.append(event)
        if entries:
            await self.dao.advancement.add_many(entries)
        return AdvancementRestoreResult(restored=len(entries))

    async def restore_all_advancements(self) -> AdvancementRestoreResult:
        self.check_permission()
        user_ids = await self.dao.user.unrestored_advancement_ids()
        restored = 0
        for user_id in user_ids:
            logic = BeyonderLogic(self.dao.session, user_id=user_id, purpose_user_id=user_id, is_admin=True)
            try:
                result = await logic.restore_advancement()
            except AdvancementAlreadyRestored:
                continue
            restored += result.restored
        return AdvancementRestoreResult(restored=restored)

    async def create_advancement(self, query: CreateAdvancement) -> AdvancementEntry:
        await self.dao.achievement.lock_history_awards()
        self.check_permission()
        user_id = await self._advancement_user_id()
        old_seq, old_ga = await self._resolve_advancement_sequence(query.old) if query.old else (None, None)
        new_seq, new_ga = await self._resolve_advancement_sequence(query.new) if query.new else (None, None)
        entry = await self._record_advancement(
            user_id, new_seq, operation='manual', old_seq=old_seq, old_ga=old_ga, new_ga=new_ga,
            occurred_at=query.occurred_at, manual=True, note=query.note,
        )
        return self._advancement_entry(await self.dao.advancement.find_one_or_none_by_id(entry.id))

    async def _record_advancement(
        self,
        user_id: int,
        new_seq: SequenceDB | None,
        *,
        operation: Literal['add', 'up', 'down', 'kill', 'manual'],
        old_seq: SequenceDB | None = None,
        old_ga: GreatAncientDB | None = None,
        new_ga: GreatAncientDB | None = None,
        occurred_at: datetime | None = None,
        manual: bool = False,
        note: str | None = None,
    ) -> AdvancementDB:
        entry = await self.dao.advancement.add_dict({
            'user_id': user_id,
            'old_seq': old_seq,
            'old_ga': old_ga,
            'new_seq': new_seq,
            'new_ga': new_ga,
            'occurred_at': occurred_at if occurred_at is not None else datetime.now(UTC),
            'operation': operation,
            'is_admin': self.is_admin,
            'manual': manual,
            'note': note,
        })
        if operation in ('add', 'up', 'manual') and new_seq is not None:
            from app.logic.achievement_history import HistoryAchievementLogic

            achievements = HistoryAchievementLogic(self.dao.session)
            await achievements.dao.user.lock_inventories(user_id)
            await achievements.award_personal(
                user_id, beyonder=True, sequence_four=new_ga is None and new_seq.number == 4,
            )
            milestones = []
            if new_ga is not None:
                milestones.append((True, new_ga.id))
                if old_ga is None and old_seq is not None and old_seq.number == 0:
                    milestones.append((False, old_seq.path_id))
            elif new_seq.number == 0:
                milestones.append((False, new_seq.path_id))
            if milestones:
                await achievements.award_advancement(user_id, milestones)
        return entry

    async def _advancement_user_id(self) -> int:
        user_id = self.purpose_user_id
        if user_id is None or not await self.dao.user.count({'id': user_id}):
            raise UserDontFind()
        return user_id

    async def _resolve_advancement_sequence(self, selection: AdvancementSequenceInput) -> tuple[SequenceDB, GreatAncientDB | None]:
        path = await self.dao.path.find_one_or_none_by_id(selection.path_id)
        if path is None:
            raise DontSearchException(path_id=selection.path_id)
        sequence = path.god if selection.number == -1 else path.sequences.get(selection.number)
        if sequence is None:
            raise SeqDontExistException(seq=selection.number)
        return sequence, path.ga if selection.number == -1 else None

    @staticmethod
    def _advancement_sequence(seq: SequenceDB, ga: GreatAncientDB | None) -> Sequence:
        rank = ga if ga is not None else seq
        return Sequence(
            seq=rank.name,
            number=rank.number,
            path=seq.path.name,
            path_id=seq.path.id,
            ga_id=seq.path.ga_id,
        )

    def _advancement_entry(self, entry: AdvancementDB) -> AdvancementEntry:
        return AdvancementEntry(
            id=entry.id,
            user_id=entry.user_id,
            occurred_at=entry.occurred_at,
            old=self._advancement_sequence(entry.old_seq, entry.old_ga) if entry.old_seq is not None else None,
            new=self._advancement_sequence(entry.new_seq, entry.new_ga) if entry.new_seq is not None else None,
            operation=entry.operation,
            is_admin=entry.is_admin,
            manual=entry.manual,
            note=entry.note,
        )
