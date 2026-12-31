import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.db.dao.models import DAO
from app.db.decor import get_dao
from app.logic.organ_quest import MOSCOW, OrganQuestLogic, current_week
from app.service.beyonder_madness import catch_up_madness, restore_madness_effects
from app.service.new_year import MIDNIGHT, pay_new_year
from app.service.weekly_leaderboard import pay_last_week


@get_dao()
async def prepare_organ_quest(*, dao: DAO) -> None:
    await OrganQuestLogic(dao.session).ensure_week(current_week())


class CoreScheduler:
    def __init__(self, scheduler: AsyncIOScheduler):
        self.scheduler = scheduler
        self.active: set[asyncio.Task] = set()

    async def run(self, job: Callable[[], Awaitable[None]]) -> None:
        task = asyncio.current_task()
        self.active.add(task)
        try:
            await job()
        finally:
            self.active.discard(task)

    async def finish_new_year(self) -> None:
        await pay_new_year()
        self.scheduler.remove_job('core_new_year_2027')

    async def start(self) -> None:
        await restore_madness_effects()
        await catch_up_madness()
        self.scheduler.add_job(
            self.run,
            args=[catch_up_madness],
            trigger='interval',
            seconds=30,
            id='core_madness',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self.scheduler.add_job(
            self.run,
            args=[prepare_organ_quest],
            trigger='cron',
            day_of_week='mon',
            hour=0,
            minute=0,
            second=0,
            timezone=MOSCOW,
            id='core_organ_quest',
            replace_existing=True,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=None,
        )
        # Retry failed or missed payouts, including after a restart. The payout
        # transaction itself prevents duplicate awards across workers.
        self.scheduler.add_job(
            self.run, args=[pay_last_week], trigger='interval', minutes=1,
            id='core_weekly_leaderboard', replace_existing=True,
            max_instances=1, coalesce=True,
        )
        # Start at midnight, catch up after downtime and retry interrupted payouts.
        self.scheduler.add_job(
            self.run, args=[self.finish_new_year], trigger='interval', minutes=1,
            next_run_time=max(MIDNIGHT, datetime.now(MOSCOW)), timezone=MOSCOW,
            id='core_new_year_2027', replace_existing=True, max_instances=1,
            coalesce=True, misfire_grace_time=None,
        )
        # Register the Monday trigger before the startup check in case midnight falls between them.
        self.scheduler.start(paused=True)
        await prepare_organ_quest()
        await pay_last_week()
        self.scheduler.resume()

    async def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            # AsyncIOScheduler dispatches shutdown on the event loop.
            await asyncio.sleep(0)
            await asyncio.gather(*self.active, return_exceptions=True)
