import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.session import run_transaction_callbacks
from app.exception.item import ItemQuantityException, ItemUseUnavailableException
from app.logic.item import ItemLogic
from app.validate.api.item import QueryItemUse


class ItemUseQuantityTests(unittest.IsolatedAsyncioTestCase):
    def test_quantity_validation_and_default(self):
        self.assertEqual(QueryItemUse(item_id=1, stack_id=2).quantity, 1)
        for quantity in (0, -1, True, 1.5):
            with self.assertRaises(ValidationError):
                QueryItemUse(item_id=1, stack_id=2, quantity=quantity)

    async def test_selected_stack_must_contain_full_quantity(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        stack = SimpleNamespace(id=2, quantity=1)
        logic.dao = SimpleNamespace(user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)))
        logic.get_user = AsyncMock(return_value=SimpleNamespace(inventory=object()))
        logic._item_stacks = AsyncMock(return_value=[stack, SimpleNamespace(id=3, quantity=10)])
        with self.assertRaises(ItemQuantityException):
            await logic._consume_self(SimpleNamespace(id=1), 2, 2)

    async def test_question_restore_rolls_back_full_quantity(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        session = SimpleNamespace(info={})
        logic.dao = SimpleNamespace(session=session)
        logic._consume_self = AsyncMock(return_value='result')
        restore = AsyncMock(return_value='key')
        reverse = AsyncMock()
        logic.store = SimpleNamespace(question=SimpleNamespace(
            restore_question_attempt=restore, reverse_question_attempt_restore=reverse,
        ))
        self.assertEqual(await logic._restore_question_limit(object(), 2, 3), 'result')
        restore.assert_awaited_once_with(1, 3)
        await run_transaction_callbacks(session, 'after_rollback')
        reverse.assert_awaited_once_with('key', 3)
        restore.return_value = None
        with self.assertRaises(ItemUseUnavailableException):
            await logic._restore_question_limit(object(), 2, 3)

    async def test_activity_restore_rolls_back_points(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        session = SimpleNamespace(info={})
        logic.dao = SimpleNamespace(session=session)
        logic._consume_self = AsyncMock(return_value='result')
        restore = AsyncMock(return_value=25)
        reverse = AsyncMock()
        logic.store = SimpleNamespace(activity=SimpleNamespace(
            restore_activity_points_limit=restore, reverse_activity_points_restore=reverse,
        ))
        self.assertEqual(await logic._eat(object(), 2, 10, 3), 'result')
        restore.assert_awaited_once_with(1, 10, 3)
        await run_transaction_callbacks(session, 'after_rollback')
        reverse.assert_awaited_once_with(1, 25)
