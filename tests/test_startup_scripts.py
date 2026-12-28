import unittest
from datetime import datetime
from unittest.mock import AsyncMock, patch

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app import startup_scripts
from app.logic.organ_quest import MOSCOW
from app.redis.base import lifespan
from app.service import scheduler


class StartupScriptsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = patch.object(startup_scripts.settings, 'STARTUP_SCRIPT_ARGS', '{}')
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_scheduler_prepares_week_before_serving_and_stops_on_exit(self):
        jobs = AsyncIOScheduler()
        with patch('app.redis.base.AsyncIOScheduler', return_value=jobs), \
             patch('app.redis.base.run_startup_scripts', new_callable=AsyncMock), \
             patch('app.redis.base.redis_client.aclose', new_callable=AsyncMock), \
             patch.object(scheduler, 'restore_madness_effects', new_callable=AsyncMock), \
             patch.object(scheduler, 'catch_up_madness', new_callable=AsyncMock) as madness, \
             patch.object(scheduler, 'pay_last_week', new_callable=AsyncMock) as payout, \
             patch.object(scheduler, 'prepare_organ_quest', new_callable=AsyncMock) as quest:
            async with lifespan(object()):
                quest.assert_awaited_once()
                madness.assert_awaited_once()
                payout.assert_awaited_once()
                self.assertTrue(jobs.running)
                trigger = jobs.get_job('core_organ_quest').trigger
                sunday = datetime(2026, 12, 27, 23, 59, 59, tzinfo=MOSCOW)
                self.assertEqual(trigger.get_next_fire_time(None, sunday), datetime(2026, 12, 28, tzinfo=MOSCOW))
                self.assertEqual(jobs.get_job('core_madness').trigger.interval.total_seconds(), 30)
            self.assertFalse(jobs.running)

    async def test_runs_in_order_before_serving_and_closes_redis(self):
        events = []

        async def first():
            events.append('first')

        async def second():
            events.append('second')

        with patch.object(startup_scripts, 'STARTUP_SCRIPTS', {'first': first, 'second': second}), \
             patch.object(startup_scripts.settings, 'STARTUP_SCRIPTS', 'first, second'), \
             patch('app.redis.base.redis_client.aclose', new_callable=AsyncMock) as close:
            async with lifespan(None):
                self.assertEqual(events, ['first', 'second'])
                close.assert_not_awaited()
            close.assert_awaited_once()

    async def test_failure_stops_startup_and_closes_redis(self):
        async def fail():
            raise RuntimeError('startup failure')

        next_script = AsyncMock()
        with patch.object(startup_scripts, 'STARTUP_SCRIPTS', {'fail': fail, 'next': next_script}), \
             patch.object(startup_scripts.settings, 'STARTUP_SCRIPTS', 'fail,next'), \
             patch('app.redis.base.redis_client.aclose', new_callable=AsyncMock) as close:
            with self.assertRaisesRegex(RuntimeError, 'startup failure'):
                async with lifespan(None):
                    self.fail('Application must not start')
            next_script.assert_not_awaited()
            close.assert_awaited_once()

    async def test_invalid_configuration_runs_nothing(self):
        task = AsyncMock()
        with patch.object(startup_scripts, 'STARTUP_SCRIPTS', {'known': task}):
            for value in ('known,missing', 'known,known'):
                with self.subTest(value=value), patch.object(startup_scripts.settings, 'STARTUP_SCRIPTS', value):
                    with self.assertRaises(ValueError):
                        await startup_scripts.run_startup_scripts()
            task.assert_not_awaited()

    async def test_restore_uses_metrics_and_respects_apply(self):
        with patch.object(startup_scripts, 'count_points', new_callable=AsyncMock, return_value=(42, 2, 7)) as count:
            await startup_scripts.restore_activity_points()
            count.assert_awaited_once_with(apply=True)
        with patch.object(startup_scripts, 'count_points', new_callable=AsyncMock, return_value=(42, 2, None)) as count:
            await startup_scripts.restore_activity_points(apply=False)
            count.assert_awaited_once_with(apply=False)
        with self.assertRaises(ValueError):
            await startup_scripts.restore_activity_points(apply='false')

    async def test_arguments_are_passed_and_invalid_arguments_stop_all_tasks(self):
        first = AsyncMock()
        async def task(*, value):
            await first(value)

        with patch.object(startup_scripts, 'STARTUP_SCRIPTS', {'task': task}), \
             patch.object(startup_scripts.settings, 'STARTUP_SCRIPTS', 'task'):
            with patch.object(startup_scripts.settings, 'STARTUP_SCRIPT_ARGS', '{"task":{"value": 42}}'):
                await startup_scripts.run_startup_scripts()
                first.assert_awaited_once_with(42)
            first.reset_mock()
            for value in ('invalid', '[]', '{"task":{"unknown": 1}}', '{"other":{}}'):
                with self.subTest(value=value), patch.object(startup_scripts.settings, 'STARTUP_SCRIPT_ARGS', value):
                    with self.assertRaises(ValueError):
                        await startup_scripts.run_startup_scripts()
            first.assert_not_awaited()
