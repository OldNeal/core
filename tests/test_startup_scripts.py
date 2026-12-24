import unittest
from unittest.mock import AsyncMock, patch

from app import startup_scripts
from app.redis.base import lifespan


class StartupScriptsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = patch.object(startup_scripts.settings, 'STARTUP_SCRIPT_ARGS', '{}')
        patcher.start()
        self.addCleanup(patcher.stop)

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
