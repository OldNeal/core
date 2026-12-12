import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.logic.shop import ShopLogic
from app.logic.achievement import AchievementLogic


def run_immediate(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value
    raise AssertionError('Mocked operation unexpectedly suspended')


class BotPaginationTests(unittest.TestCase):
    def test_shop_only_describes_selected_page(self):
        logic = object.__new__(ShopLogic)
        logic.buyer = AsyncMock(return_value=object())
        logic.sketches = AsyncMock(return_value={})
        logic.describe = AsyncMock(side_effect=lambda code, *args: code)
        catalog = {str(i): object() for i in range(10)}
        # Validate which entries are described without constructing full offer models.
        with patch('app.logic.shop.load_catalog', AsyncMock(return_value=catalog)), \
             patch('app.logic.shop.ShopOfferPage', side_effect=lambda **values: values):
            result = run_immediate(logic.offers_page(99, 8))
        self.assertEqual((result['page'], result['pages'], result['count']), (1, 2, 10))
        self.assertEqual(result['offers'], ['8', '9'])
        self.assertEqual(logic.describe.await_count, 2)

    def test_achievement_series_are_grouped_before_pagination(self):
        logic = object.__new__(AchievementLogic)
        entries = [SimpleNamespace(code=f'c{i}', metric=f'm{i // 2}', threshold=i,
                                   earned_at=object(), current_value=1) for i in range(12)]
        logic.collection = AsyncMock(return_value=entries)
        with patch('app.logic.achievement.AchievementSeriesPage', side_effect=lambda **values: values):
            result = run_immediate(logic.collection_page(1, 1, 5, False, False))
        self.assertEqual((result['page'], result['pages']), (1, 2))
        self.assertEqual([x.code for x in result['series'][0]], ['c10', 'c11'])


if __name__ == '__main__':
    unittest.main()
