import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.exception.newspaper import NewsPaperPermissioError
from app.logic.newspaper import NewsPaperLogic


class NewspaperRankTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_rank_cannot_be_changed_by_editor_actions(self):
        for is_make in (True, False):
            with self.subTest(is_make=is_make):
                owner = SimpleNamespace(id=1)
                reader = SimpleNamespace(rank=0)
                paper = SimpleNamespace(
                    awaitable_attrs=SimpleNamespace(readers=AsyncMock()()),
                    reader_user_ids={owner.id: reader},
                )
                logic = object.__new__(NewsPaperLogic)
                logic.news_paper_id = 1
                logic.purpose_user_id = owner.id
                logic.check_permission = AsyncMock(return_value=(owner, paper))
                logic.check_reader = AsyncMock(return_value=owner)
                logic.dao = SimpleNamespace(flush=AsyncMock())

                with self.assertRaises(NewsPaperPermissioError):
                    await logic.redact_rank(is_make)

                self.assertEqual(reader.rank, 0)
                logic.dao.flush.assert_not_awaited()
