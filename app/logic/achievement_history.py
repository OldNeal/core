from functools import partial

from app.logic.achievement_catalog.catalog import HISTORY_ACHIEVEMENTS, PERSONAL_ADVANCEMENT_ACHIEVEMENTS
from app.logic.achievement import AchievementLogic


class HistoryAchievementLogic(AchievementLogic):
    async def award_personal(self, user_id: int, *, beyonder: bool, sequence_four: bool):
        reached_codes = set()
        if beyonder:
            reached_codes.add('first_beyonder')
        if sequence_four:
            reached_codes.add('first_sequence_four')
        candidates = {entry.code: entry.points for entry in PERSONAL_ADVANCEMENT_ACHIEVEMENTS
                      if entry.code in reached_codes}
        awarded = await self.award(user_id, candidates)
        for code in sorted(awarded):
            self.dao.session.info.setdefault('after_commit', []).append(
                partial(self.botlog.achievement_award, user_id, code, candidates[code]),
            )

    async def reconcile_personal(self, user_id: int):
        beyonder, sequence_four = await self.dao.achievement.personal_history(user_id)
        await self.award_personal(user_id, beyonder=beyonder, sequence_four=sequence_four)

    async def award_advancement(self, user_id: int, milestones: list[tuple[bool, int | None]]):
        session = self.dao.session
        await self.dao.achievement.lock_history_awards()
        if not await self.dao.user.lock_inventories(user_id):
            return

        candidates = {}
        for is_ga, scope_id in milestones:
            by_code = {entry.code: entry for entry in HISTORY_ACHIEVEMENTS}
            personal = by_code['first_ga' if is_ga else 'first_zero']
            global_entry = by_code['world_first_ga' if is_ga else 'world_first_zero']
            candidates[personal.code] = personal.points
            scopes = [(None, global_entry.code)]
            if scope_id is not None:
                scopes.append((scope_id, f'{global_entry.code}_{scope_id}'))
            for scope, code in scopes:
                if await self.dao.achievement.first_history_user(is_ga, scope) != user_id:
                    continue
                if not await self.dao.achievement.code_exists(code):
                    candidates[code] = global_entry.points

        awarded = await self.award(user_id, candidates)
        for code in sorted(awarded):
            session.info.setdefault('after_commit', []).append(
                partial(self.botlog.achievement_award, user_id, code, candidates[code]),
            )
