import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.depends.session import run_transaction_callbacks
from app.logic.shop import ShopLogic, calendar_end
from app.redis.store import store
from app.validate.logic.shop import Offer
from run import app


class ShopTests(unittest.IsolatedAsyncioTestCase):
    async def test_offer_can_disable_multiple_purchase(self):
        offer = Offer(item='reward', prices={'free': {}}, parameters={'allow_multiple': False})
        logic = ShopLogic(AsyncSession(), user_id=1)
        logic.dao.user.lock_inventories = AsyncMock(return_value=True)
        with patch('app.logic.shop.load_catalog', AsyncMock(return_value={'sample': offer})):
            from app.exception.shop import ShopPurchaseRejected
            from app.validate.api.shop import ShopBuy
            with self.assertRaises(ShopPurchaseRejected) as error:
                await logic.buy('sample', ShopBuy(price='free', quantity=2))
            self.assertEqual(error.exception.kwargs['reason'], 'multiple_purchase_disabled')

    async def test_purchase_rejection_releases_database_changes_and_commit_failure_releases_stock(self):
        catalog = {'sample': Offer(item='reward', prices={'trade': {'a': 2, 'b': 1}}, stock=5)}
        sketches = {
            tag: SimpleNamespace(
                id=index, tag=tag, name=tag, hash=tag, description=None, emodzi=None,
                custom_emodzi_id=None, data={}, actions={}, parameters={},
            )
            for index, tag in enumerate(('reward', 'a', 'b'), start=1)
        }
        buyer = SimpleNamespace(id=1, inventory=SimpleNamespace(id=1), is_ban=False, beyonder=None, member=None)
        session = AsyncSession()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.flush = AsyncMock()
        context = AsyncMock()
        context.__aenter__.return_value = session
        take = AsyncMock()
        credit = AsyncMock()
        balances = {2: 4, 3: 1}

        async def stacks(inventory, sketch_id):
            return [SimpleNamespace(quantity=balances[sketch_id])] if sketch_id in balances else []

        with (
            patch('app.api.depends.session.async_session_maker', return_value=context),
            patch('app.logic.shop.load_catalog', AsyncMock(return_value=catalog)),
            patch.object(ShopLogic, 'buyer', AsyncMock(return_value=buyer)),
            patch.object(ShopLogic, 'sketches', AsyncMock(return_value=sketches)),
            patch('app.db.dao.models.UserDAO.lock_inventories', AsyncMock(return_value=True)),
            patch.object(ShopLogic, '_item_stacks', side_effect=stacks),
            patch.object(ShopLogic, '_take_items', take),
            patch.object(ShopLogic, '_credit_item', credit),
            patch.object(store.shop, 'reserve', AsyncMock(return_value=[0, 0, 1, 2, 3])) as reserve,
            patch.object(store.shop, 'release', AsyncMock()) as release,
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app, raise_app_exceptions=False),
                base_url='http://test', headers={'user_id': '1'},
            ) as client:
                body = {'price': 'trade', 'quantity': 2}
                response = await client.post('/shop/sample/buy', json=body)
                self.assertEqual(response.status_code, 409, response.text)
                take.assert_not_awaited()
                reserve.assert_not_awaited()

                balances[3] = 2
                session.commit.side_effect = RuntimeError('commit failed')
                response = await client.post('/shop/sample/buy', json=body)
                self.assertEqual(response.status_code, 500, response.text)
                release.assert_awaited_once()
                session.rollback.assert_awaited()

                session.commit.side_effect = None
                response = await client.post('/shop/sample/buy', json=body)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['item']['quantity'], 2)
                self.assertEqual(
                    {item['tag']: item['quantity'] for item in response.json()['paid']},
                    {'a': 4, 'b': 2},
                )
                await run_transaction_callbacks(session, 'after_rollback')
                release.assert_awaited_once()

    def test_calendar_boundaries_use_moscow_midnight(self):
        now = datetime(2026, 12, 31, 20, 59, tzinfo=timezone.utc)
        boundary = datetime(2026, 12, 31, 21, tzinfo=timezone.utc)
        self.assertEqual(calendar_end(now, 'day'), boundary)
        self.assertEqual(calendar_end(now, 'month'), boundary)
        self.assertEqual(calendar_end(now, 'week'), datetime(2027, 1, 3, 21, tzinfo=timezone.utc))
