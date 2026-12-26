import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.session import run_transaction_callbacks
from app.exception.item import ItemQuantityException, ItemTransferUnavailableException, ItemUseUnavailableException
from app.logic.item import ItemLogic
from app.logic.organ import WarehouseLogic
from app.logic.promocode import PromoCodeLogic
from app.validate.api.item import ItemParameters, QueryItemUse
from app.validate.api.organ import WarehouseTransfer


class ItemUseQuantityTests(unittest.IsolatedAsyncioTestCase):
    def test_parameters_default_to_allowed(self):
        self.assertEqual(ItemParameters().model_dump(), {
            'transferable': True, 'player_transfer_allowed': True, 'usable': True, 'consumable': True, 'stackable': True,
            'cooldown_seconds': 0,
            'warehouse_deposit_allowed': True, 'promocode_allowed': True,
        })

    async def test_disabled_item_use(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        sketch = SimpleNamespace(parameters={'usable': False}, actions={'restore_llm_limit': {}})
        logic.dao = SimpleNamespace(item_sketch=SimpleNamespace(query_by_id=AsyncMock(return_value=sketch)))
        logic._restore_llm_limit = AsyncMock()
        with self.assertRaises(ItemUseUnavailableException):
            await logic.use(QueryItemUse(item_id=1, stack_id=2))
        logic._restore_llm_limit.assert_not_awaited()

    async def test_disabled_transfer_including_letter(self):
        logic = ItemLogic(AsyncSession(), user_id=1, purpose_user_id=2)
        sketch = SimpleNamespace(parameters={'player_transfer_allowed': False})
        logic.dao = SimpleNamespace(
            user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)),
            item_sketch=SimpleNamespace(query_by_id=AsyncMock(return_value=sketch)),
        )
        logic.get_user = AsyncMock()
        logic.move_stacks = AsyncMock()
        with self.assertRaises(ItemTransferUnavailableException):
            await logic.transfer(1, 1)
        with self.assertRaises(ItemTransferUnavailableException):
            await logic._transfer(1, 1, use=QueryItemUse(item_id=1, stack_id=2), sketch=sketch)
        logic.move_stacks.assert_not_awaited()

    def test_promocode_reward_restrictions(self):
        for parameters in ({'transferable': False}, {'promocode_allowed': False}):
            with self.assertRaises(ItemTransferUnavailableException):
                PromoCodeLogic._check_reward(SimpleNamespace(parameters=parameters))
        PromoCodeLogic._check_reward(SimpleNamespace(parameters={}))

    async def test_disabled_warehouse_deposit(self):
        logic = WarehouseLogic(AsyncSession(), user_id=1)
        sketch = SimpleNamespace(parameters={'warehouse_deposit_allowed': False})
        logic.dao = SimpleNamespace(
            user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)),
            item_sketch=SimpleNamespace(query_by_id=AsyncMock(return_value=sketch)),
        )
        logic._member = AsyncMock()
        logic._warehouse = AsyncMock()
        logic._info = AsyncMock(return_value=SimpleNamespace(permissions=SimpleNamespace(deposit=True)))
        logic._inventory = AsyncMock()
        with self.assertRaises(ItemTransferUnavailableException):
            await logic.transfer(WarehouseTransfer(item_id=1, target_warehouse_id=2))
        logic._inventory.assert_not_awaited()

    def test_quantity_validation_and_default(self):
        self.assertEqual(QueryItemUse(item_id=1, stack_id=2).quantity, 1)
        for quantity in (0, -1, True, 1.5):
            with self.assertRaises(ValidationError):
                QueryItemUse(item_id=1, stack_id=2, quantity=quantity)

    async def test_unstackable_credit_creates_individual_items(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        logic.dao = SimpleNamespace(
            item_sketch=SimpleNamespace(query_by_id=AsyncMock(return_value=SimpleNamespace(parameters={'stackable': False}))),
            session=SimpleNamespace(add=lambda item: None),
        )
        stacks = []
        await logic._credit_item(stacks, 1, 2, 3, {'example': 'value'})
        self.assertEqual([item.quantity for item in stacks], [1, 1, 1])
        self.assertEqual([item.data for item in stacks], [{'example': 'value'}] * 3)

    async def test_selected_stack_must_contain_full_quantity(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        stack = SimpleNamespace(id=2, quantity=1)
        logic.dao = SimpleNamespace(user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)))
        logic.get_user = AsyncMock(return_value=SimpleNamespace(inventory=object()))
        logic._item_stacks = AsyncMock(return_value=[stack, SimpleNamespace(id=3, quantity=10)])
        with self.assertRaises(ItemQuantityException):
            await logic._consume_self(SimpleNamespace(id=1), 2, 2)

    async def test_non_consumable_item_keeps_quantity(self):
        logic = ItemLogic(AsyncSession(), user_id=1)
        stack = SimpleNamespace(id=2, quantity=3)
        logic.dao = SimpleNamespace(
            user=SimpleNamespace(lock_inventories=AsyncMock(return_value=True)),
            flush=AsyncMock(),
        )
        logic.get_user = AsyncMock(return_value=SimpleNamespace(inventory=object()))
        logic._item_stacks = AsyncMock(return_value=[stack])
        logic._take_items = AsyncMock()
        logic.return_query_body = lambda user: None
        logic.item_info = lambda sketch, quantity: quantity
        # Inspect the quantity before response validation; inventory is unchanged.
        from unittest.mock import patch
        with patch('app.logic.item.AnswerItemChange', side_effect=lambda **kwargs: kwargs):
            result = await logic._consume_self(SimpleNamespace(id=1, parameters={'consumable': False}), 2, 2)
        self.assertEqual(result['item'], 3)
        logic._take_items.assert_not_awaited()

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
