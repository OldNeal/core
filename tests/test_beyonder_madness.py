import unittest
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models.beyonder import AdvancementDB, BeyonderDB, GreatAncientDB, PathDB, SequenceDB
from app.db.models.buff import BuffGrantDB
from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB
from app.db.models.main import UserDB
from app.db.models.organ import MemberDB, OrganDB
from app.exception.beyonder import HaveActivityPointsError
from app.exception.item import ItemUseUnavailableException
from app.exception.shop import ShopPurchaseRejected
from app.logic.action import ActionLogic
from app.logic.action_catalog import ACTIONS, Action
from app.logic.beyonder import BeyonderLogic
from app.logic.shop import ShopLogic
from app.validate.api.shop import ShopBuy
from app.logic import beyonder_madness as madness
from app.logic.buff_catalog import CATALOG, BuffDefinition
from app.validate.api.action import QueryAction
from app.validate.api.item import QueryItemUse
from app.logic.buff import BuffEngine
from app.validate.api.buff import BuffGrantInput, BuffPage
from fastapi import HTTPException
from app.service.beyonder_madness import process_madness_day, restore_madness_effects


@unittest.skipUnless(find_spec('aiosqlite'), 'Для тестовой базы нужен aiosqlite')
class MadnessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine('sqlite+aiosqlite://')
        self.addAsyncCleanup(engine.dispose)
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            tables = [t for t in Base.metadata.sorted_tables if t.name != 'OrganEventDB']
            await conn.run_sync(Base.metadata.create_all, tables=tables)
        for target in (
            'app.db.dao.buff.BuffDAO.lock',
            'app.db.dao.achievement.AchievementDAO.lock_history_awards',
            'app.logic.achievement_history.HistoryAchievementLogic.award_personal',
        ):
            mock = patch(target, new_callable=AsyncMock)
            mock.start()
            self.addCleanup(mock.stop)
        self.start = datetime.now(UTC).replace(microsecond=0)
        async with self.sessions.begin() as session:
            ga = GreatAncientDB(name='ВД', group='А')
            other = GreatAncientDB(name='Другой ВД', group='Б')
            for name, ancient in [('А', ga), ('Б', ga), ('В', other)]:
                path = PathDB(ga=ancient)
                session.add_all(SequenceDB(path=path, number=n, name=f'{name}{n}') for n in range(10))
            await session.flush()

    async def player(self, rank, points, *, bonus=0):
        async with self.sessions.begin() as session:
            seq = await session.scalar(select(SequenceDB).where(SequenceDB.name == f'А{max(rank, 0)}'))
            user = UserDB(name='Игрок', madness_points=points, madness_bonus=bonus)
            user.beyonder = BeyonderDB(seq=seq, ga=seq.path.ga if rank == -1 else None)
            session.add(user)
            await session.flush()
            return user.id

    async def advance(self, days):
        now = self.start + timedelta(days=days)
        with patch('app.db.decor.async_session_maker', self.sessions):
            while await process_madness_day(now):
                pass

    async def test_catch_up_and_mortal(self):
        user_id = await self.player(9, 2097)
        await self.advance(0)
        await self.advance(2)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (9, 2099))
        await self.advance(5)
        await self.advance(5)
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            info = await logic.info()
            self.assertIsNone(info.beyonder)
            self.assertEqual(info.madness.points, 2040)
            history = await logic.advancement_history(0, 5)
            self.assertEqual(history.total, 1)
            self.assertEqual(history.entries[0].operation, 'down')
            await logic.drink('А0')
            self.assertEqual((await logic.info()).madness.points, 2040)
            await logic.kill()
            self.assertEqual((await logic.info()).madness.points, 0)

    async def test_ancient_and_occupied_zero(self):
        user_id = await self.player(-1, 540)
        await self.advance(0)
        await self.advance(3)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (0, 600))
        other = await self.player(-1, 540)
        await self.advance(6)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, other).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (1, 600))

    async def test_promotion_preview_matches_actual_changes(self):
        user_id = await self.player(6, 1490, bonus=2)
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            preview = await logic.promotion_preview('Б0', None)
            before = await logic.info()
            self.assertEqual(before.madness.points, 1490)
            self.assertEqual(preview['points_after'], 1505)
            self.assertEqual(preview['stage_after'], 'Критическое')
            await logic.upseq(path_name='Б0')
            after = await logic.info()
            self.assertEqual(preview['points_after'], after.madness.points)
            self.assertEqual(preview['growth_after'], after.madness.daily_growth)
            self.assertEqual(preview['calming_after'], after.madness.daily_calming)
            self.assertEqual(preview['threshold_after'], after.madness.threshold)
            self.assertEqual(preview['stage_after'], after.madness.stage)

    async def test_switch_and_rollback(self):
        user_id = await self.player(6, 0)
        await self.advance(0)
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            await logic.upseq(path_name='Б0')
            info = await logic.info()
            self.assertEqual((info.madness.points, info.madness.daily_bonus), (15, 1))
            await BeyonderLogic(session, user_id, is_admin=True).upseq(path_name='В0')
            info = await logic.info()
            self.assertEqual((info.madness.points, info.madness.daily_bonus), (3015, 251))
        await self.advance(3)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.path_name, info.beyonder.seq), ('Б0', 5))
            self.assertEqual((info.madness.points, info.madness.daily_bonus), (3771, 0))
        await self.advance(6)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.path_name, info.beyonder.seq), ('Б0', 6))

    async def test_protection_and_no_automatic_loss_of_control(self):
        user_id = await self.player(5, 5000)
        await self.advance(0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_protected_until = self.start + timedelta(days=3, hours=1)
        await self.advance(3)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (5, 5003))
        await self.advance(6)
        async with self.sessions() as session:
            info = await BeyonderLogic(session, user_id).info()
            self.assertEqual((info.beyonder.seq, info.madness.points), (6, 5006))

    async def test_notifications_follow_crossings_and_commit(self):
        user_id = await self.player(9, 1679)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.tg_id = 123
        await self.advance(0)
        with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
            await self.advance(1)
            self.assertEqual([call.args[0] for call in send.await_args_list], ['warning'])
            self.assertEqual(send.await_args.args[4:7], (user_id, 1680, 2100))
            await self.advance(2)
            self.assertEqual(send.await_count, 1)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_points = 2099
        with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
            await self.advance(3)
            self.assertEqual([call.args[0] for call in send.await_args_list], ['threshold', 'loss'])
            self.assertEqual(send.await_args.args[-1], 'Смертный')

    async def test_promotion_notifications_are_deferred(self):
        user_id = await self.player(6, 0)
        async with self.sessions() as session:
            logic = BeyonderLogic(session, user_id, is_admin=True)
            with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
                await logic.upseq(path_name='В0')
                self.assertEqual(send.await_count, 0)
                callbacks = session.info['after_commit']
                self.assertEqual([callback.args[0] for callback in callbacks], ['warning', 'threshold'])
                await session.rollback()
                self.assertEqual(send.await_count, 0)

    async def test_protection_expiration_notifies_once(self):
        user_id = await self.player(5, 100)
        await self.advance(0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_protected_until = self.start + timedelta(days=1)
        with patch('app.redis.message.MessageStore.save_madness_notification', new_callable=AsyncMock) as send:
            await self.advance(2)
            self.assertEqual([call.args[0] for call in send.await_args_list], ['protection_end'])

    async def test_study_preview_returns_current_progress(self):
        user_id = await self.player(9, 0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.beyonder.next_upseq = datetime.now() + timedelta(days=1)
            user.beyonder.study_points = 10
        async with self.sessions.begin() as session:
            result = await ActionLogic(session, user_id).execute(
                QueryAction(code='study_method_action', points=0),
            )
            self.assertEqual(result.result.points.study_points.new, 10)
            self.assertEqual(result.result.time.seconds, 0)

    async def test_organ_shop_and_independent_buff_expiry(self):
        self.start = datetime(2026, 12, 1, tzinfo=UTC)
        async with self.sessions.begin() as session:
            organ = OrganDB(name='Организация')
            points = ItemSketchDB(name='Очки организации', tag='organ_point', hash='points')
            reward = ItemSketchDB(name='Хорошая память', tag='organ_answer_reward', hash='reward')
            buyer = UserDB(name='Покупатель', member=MemberDB(organ=organ),
                           inventory=InventoryDB(items=[ItemDB(sketch=points, quantity=220)]))
            peer = UserDB(name='Участник', member=MemberDB(organ=organ), beyonder=None)
            outsider = UserDB(name='Гость', member=None, beyonder=None)
            session.add_all([buyer, peer, outsider, reward])
            await session.flush()
            purchase = ShopBuy(price='organ_point', quantity=4)
            with self.assertRaises(ShopPurchaseRejected):
                await ShopLogic(session, outsider.id).buy(reward.tag, purchase)
            shop = ShopLogic(session, buyer.id)
            with patch.object(shop.store.shop, 'reserve', AsyncMock(return_value=[0] * 5)):
                result = await shop.buy(reward.tag, purchase)
            self.assertEqual(result.paid[0].quantity, 220)
            stack = await shop.dao.item.query_by_user_id_and_tag(buyer.id, reward.tag)
            query = QueryItemUse(item_id=reward.id, stack_id=stack.id)
            with patch('app.logic.buff.now', return_value=self.start):
                await shop.use(query, 'first')
                await shop.use(query, 'first')
            with patch('app.logic.buff.now', return_value=self.start + timedelta(hours=6)):
                await shop.use(query.model_copy(update={'quantity': 2}), 'second')
                with self.assertRaises(ItemUseUnavailableException):
                    await shop.use(query, 'fourth')
                self.assertEqual(stack.quantity, 1)
        async with self.sessions() as session:
            with patch('app.logic.buff.now', return_value=self.start + timedelta(hours=6)):
                page = await BuffEngine(session).list_organ(peer.id, False, 0, 5)
                self.assertEqual(len(page['items'][0]['sources']), 3)
            for hours, expected in ((7, 136), (24, 124), (30, 100)):
                with patch('app.logic.buff.now', return_value=self.start + timedelta(hours=hours)):
                    engine = BuffEngine(session)
                    self.assertEqual(await engine.activity_amount(peer.id, 'question_answer', 100), expected)
                    self.assertEqual(await engine.activity_amount(outsider.id, 'question_answer', 100), 100)

    async def test_clarity_cooldown_survives_new_inventory_request(self):
        user_id = await self.player(9, 8)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            sketch = ItemSketchDB(name='Настой ясности', tag='clarity_potion', hash='clarity')
            stack = ItemDB(sketch=sketch, quantity=3)
            user.inventory = InventoryDB(items=[stack])
            await session.flush()
            query = QueryItemUse(item_id=sketch.id, stack_id=stack.id)
            with patch('app.logic.item.now', return_value=self.start):
                logic = ActionLogic(session, user_id)
                with self.assertRaises(ItemUseUnavailableException):
                    await logic.use(query.model_copy(update={'quantity': 2}))
                await logic.use(query, 'first')
                await logic.use(query, 'first')
                self.assertEqual((user.madness_points, stack.quantity), (3, 2))
        async with self.sessions.begin() as session:
            logic = ActionLogic(session, user_id)
            with patch('app.logic.item.now', return_value=self.start + timedelta(days=6)):
                with self.assertRaises(ItemUseUnavailableException):
                    await logic.use(query)
            with patch('app.logic.item.now', return_value=self.start + timedelta(days=7)):
                await logic.use(query)
                user = await session.get(UserDB, user_id)
                self.assertEqual(user.madness_points, 0)
                with self.assertRaises(ItemUseUnavailableException):
                    await logic.use(query)
                self.assertEqual((await session.get(ItemDB, query.stack_id)).quantity, 1)

    async def test_item_action_retries_after_last_item_consumed(self):
        user_id = await self.player(9, 0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            sketch = ItemSketchDB(
                name='Напиток', tag='drink', hash='drink',
                actions={'drink': {'handler': 'restore_question_limit'}},
            )
            stack = ItemDB(sketch=sketch, quantity=1)
            user.inventory = InventoryDB(items=[stack])
            await session.flush()
            query = QueryAction(code='drink', item=QueryItemUse(item_id=sketch.id, stack_id=stack.id))
        with patch('app.redis.question.QuestionStore.restore_question_attempt', new_callable=AsyncMock) as restore:
            async with self.sessions.begin() as session:
                first = await ActionLogic(session, user_id).execute(query, 'drink-1')
            async with self.sessions.begin() as session:
                logic = ActionLogic(session, user_id)
                self.assertEqual(await logic.execute(query, 'drink-1'), first)
                self.assertEqual(first.result.item.quantity, 0)
                with self.assertRaises(HTTPException):
                    await logic.execute(query.model_copy(update={'code': 'other'}), 'drink-1')
            restore.assert_awaited_once()

    async def test_ability_pays_once_and_rolls_back_rejected_effect(self):
        user_id = await self.player(9, 0)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            sketch = ItemSketchDB(name='Очки активности', tag='activity_point', hash='points')
            user.inventory = InventoryDB(items=[ItemDB(sketch=sketch, quantity=50)])
        effect = BuffDefinition('focus', 'Фокус', 'Бонус', 'buff', '+{value:g}', action='question_answer')
        grant = BuffGrantInput(definition='focus', scope='personal', target_id=1, source='ability:focus')
        ability = Action('ability', 'Фокус', 'Бонус', 'grant_buff', None, [9], 20, grant)
        query = QueryAction(code='focus')
        with patch.dict(CATALOG, focus=effect), patch.dict(ACTIONS, focus=ability):
            async with self.sessions.begin() as session:
                logic = ActionLogic(session, user_id)
                self.assertIn('focus', [action.code for action in await logic.list_actions()])
                first = await logic.execute(query, 'focus-1')
                self.assertEqual(first.result.buff.target_id, user_id)
                self.assertEqual(first.result.activity_points, 30)
            async with self.sessions.begin() as session:
                retry = await ActionLogic(session, user_id).execute(query, 'focus-1')
                self.assertEqual(first, retry)
            with self.assertRaises(HTTPException):
                async with self.sessions.begin() as session:
                    await ActionLogic(session, user_id).execute(query, 'focus-2')
            async with self.sessions.begin() as session:
                self.assertEqual((await ActionLogic(session, user_id).info()).activity_points, 30)

    async def test_meditation_caps_cost_and_preserves_inventory_on_failure(self):
        async with self.sessions.begin() as session:
            sketch = ItemSketchDB(name='Очки активности', tag='activity_point', hash='points')
            inventory = InventoryDB(items=[ItemDB(sketch=sketch, quantity=n) for n in (100, 250)])
            user = UserDB(name='Игрок', madness_points=4, inventory=inventory)
            session.add(user)
            await session.flush()
            user_id = user.id
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            self.assertEqual((await logic.info()).activity_points, 350)
            with self.assertRaises(HaveActivityPointsError):
                await logic.meditate(4)
            user = await logic.get_user()
            self.assertEqual(user.madness_points, 4)
            items = await user.inventory.awaitable_attrs.items
            items[0].quantity += 100
            await logic.meditate(1)
        async with self.sessions.begin() as session:
            result = await BeyonderLogic(session, user_id).meditate(10)
            self.assertEqual((result.removed, result.spent, result.activity_points), (3, 300, 50))
            self.assertEqual(result.madness.points, 0)

    async def madness_grants(self, session, user_id):
        return (await session.scalars(select(BuffGrantDB).where(
            BuffGrantDB.definition == 'madness', BuffGrantDB.scope == 'personal',
            BuffGrantDB.target_id == user_id,
        ).order_by(BuffGrantDB.id))).all()

    async def test_madness_buff_tracks_daily_crossings_without_duplicates(self):
        user_id = await self.player(9, 1678)
        await self.advance(0)
        await self.advance(1)
        async with self.sessions() as session:
            info = (await BeyonderLogic(session, user_id).info()).madness
            self.assertEqual(info.points, 1679)
            self.assertIsNone(info.stage)
            self.assertEqual(await self.madness_grants(session, user_id), [])
        await self.advance(2)
        async with self.sessions.begin() as session:
            info = (await BeyonderLogic(session, user_id).info()).madness
            self.assertEqual((info.points, info.stage), (1680, 'Предупреждение'))
            rows = await self.madness_grants(session, user_id)
            self.assertEqual([(r.source, r.magnitude, r.revoked_at) for r in rows], [('Безумие', 1, None)])
            user = await session.get(UserDB, user_id)
            user.madness_points = 2099
            user.madness_protected_until = self.start + timedelta(days=10)
        await self.advance(3)
        await self.advance(4)
        async with self.sessions() as session:
            info = (await BeyonderLogic(session, user_id).info()).madness
            self.assertEqual(info.stage, 'Критическое')
            rows = await self.madness_grants(session, user_id)
            active = [r for r in rows if r.revoked_at is None]
            self.assertEqual([(r.source, r.magnitude) for r in active], [('Безумие', 2)])
            self.assertTrue(any(r.magnitude == 1 and r.revoked_at is not None for r in rows))

    async def test_meditation_and_kill_remove_madness_buff_with_history(self):
        user_id = await self.player(9, 1680)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            sketch = ItemSketchDB(name='Очки активности', tag='activity_point', hash='madness-points')
            user.inventory = InventoryDB(items=[ItemDB(sketch=sketch, quantity=200)])
        await self.advance(0)
        await self.advance(1)
        async with self.sessions.begin() as session:
            result = await BeyonderLogic(session, user_id).meditate(2)
            self.assertIsNone(result.madness.stage)
            rows = await self.madness_grants(session, user_id)
            self.assertEqual(len(rows), 1)
            self.assertIsNotNone(rows[0].revoked_at)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            user.madness_points = 2100
            user.madness_protected_until = self.start + timedelta(days=10)
        await self.advance(2)
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            self.assertEqual((await logic.info()).madness.stage, 'Критическое')
            await logic.kill()
            self.assertIsNone((await logic.info()).madness.stage)
            rows = await self.madness_grants(session, user_id)
            self.assertTrue(all(r.revoked_at is not None for r in rows))

    async def test_system_madness_buff_cannot_be_manually_granted_or_revoked(self):
        user_id = await self.player(9, 1680)
        await self.advance(0)
        await self.advance(1)
        async with self.sessions.begin() as session:
            engine = BuffEngine(session)
            row = (await self.madness_grants(session, user_id))[0]
            with self.assertRaises(HTTPException):
                await engine.grant(BuffGrantInput(definition='madness', scope='personal',
                                                   target_id=user_id, source='Ручная выдача'))
            with self.assertRaises(HTTPException):
                await engine.revoke(row.id)
            self.assertIsNone(row.revoked_at)

    async def test_startup_restores_missing_madness_effect_once(self):
        user_id = await self.player(9, 1680)
        with patch('app.db.decor.async_session_maker', self.sessions):
            await restore_madness_effects()
            await restore_madness_effects()
        async with self.sessions() as session:
            rows = await self.madness_grants(session, user_id)
            self.assertEqual([(r.source, r.magnitude, r.revoked_at) for r in rows],
                             [('Безумие', 1, None)])
            page = await BuffEngine(session).list_user(user_id, None, None, False, 0, 5)
            effect = next(item for item in BuffPage.model_validate(page).items if item.definition == 'madness')
            self.assertEqual((effect.kind, effect.sources[0].scope), ('debuff', 'system'))
            self.assertIn('Предупреждение', effect.bonus)

    async def test_daily_rates_are_granted_on_drink_and_removed_on_kill(self):
        async with self.sessions.begin() as session:
            user = UserDB(name='Смертный')
            session.add(user)
            await session.flush()
            user_id = user.id
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            await logic.drink('А0')
            rows = (await session.scalars(select(BuffGrantDB).where(
                BuffGrantDB.target_id == user_id, BuffGrantDB.revoked_at.is_(None),
            ))).all()
            self.assertEqual({r.definition: r.magnitude for r in rows},
                             {madness.GROWTH: 26, madness.CALMING: 25})
            await logic.kill()
            self.assertTrue(all(r.revoked_at is not None for r in rows))

    async def test_rates_follow_sequence_and_are_used_for_daily_change(self):
        user_id = await self.player(9, 0)
        with patch('app.db.decor.async_session_maker', self.sessions):
            await restore_madness_effects()
            await restore_madness_effects()
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id, is_admin=True)
            await logic.upseq(new_seq_number=5)
            user = await logic.get_user()
            rows = (await session.scalars(select(BuffGrantDB).where(
                BuffGrantDB.target_id == user_id, BuffGrantDB.revoked_at.is_(None),
            ))).all()
            self.assertEqual({r.definition: r.magnitude for r in rows},
                             {madness.GROWTH: 21, madness.CALMING: 20})
            rates = await madness.daily_rates(BuffEngine(session), user)
            before = user.madness_points
            madness.apply_day(user, self.start, rates)
            self.assertEqual(user.madness_points, before + 1)

    async def test_manual_madness_effects_apply_and_consume_uses(self):
        user_id = await self.player(9, 100)
        async with self.sessions.begin() as session:
            engine = BuffEngine(session)
            for definition, magnitude in [('madness_growth_bonus', 7), ('madness_calming_bonus', 4)]:
                await engine.grant(BuffGrantInput(definition=definition, scope='personal', target_id=user_id,
                                                  source='test', magnitude=magnitude, uses=1))
            user = await BeyonderLogic(session, user_id).get_user()
            self.assertEqual(await madness.daily_rates(engine, user), (33, 29))
            self.assertEqual(await madness.daily_rates(engine, user), (26, 25))

    async def test_candle_bonus_consumed_after_effective_meditation(self):
        user_id = await self.player(9, 5)
        async with self.sessions.begin() as session:
            user = await session.get(UserDB, user_id)
            sketch = ItemSketchDB(name='Очки активности', tag='activity_point', hash='candle-points')
            user.inventory = InventoryDB(items=[ItemDB(sketch=sketch, quantity=300)])
            await BuffEngine(session).grant(BuffGrantInput(
                definition='night_candle_calm', scope='personal', target_id=user_id, source='test', uses=1))
        async with self.sessions.begin() as session:
            logic = BeyonderLogic(session, user_id)
            first = await logic.meditate(1)
            second = await logic.meditate(1)
            self.assertEqual((first.removed, first.spent, second.removed), (2, 100, 1))

    async def test_amulet_reduces_daily_growth(self):
        user_id = await self.player(9, 100)
        async with self.sessions.begin() as session:
            engine = BuffEngine(session)
            await engine.grant(BuffGrantInput(
                definition='clear_mind_amulet', scope='personal', target_id=user_id,
                source='test', duration_seconds=604800))
            user = await BeyonderLogic(session, user_id).get_user()
            self.assertEqual(await madness.daily_rates(engine, user), (20, 25))
