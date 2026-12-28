from asyncio import to_thread
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from app.constants import ORGAN_POINTS_TAG
from app.db.models.item import InventoryDB
from app.exception.base import UserDontFind
from app.exception.shop import ShopOfferNotFound, ShopPurchaseRejected, ShopUnavailable
from app.logic.item import ItemLogic
from app.redis.shop import ShopCounter, ShopHashs
from app.validate.api.shop import ShopAvailability, ShopBuy, ShopOffer, ShopOfferPage, ShopPurchase
from app.validate.logic.shop import Catalog, Offer

METADATA = Path(__file__).with_name('shop_catalog') / 'metadata.json'
SHOP_TZ = ZoneInfo('Europe/Moscow')


async def load_catalog():
    try:
        return Catalog.model_validate_json(await to_thread(METADATA.read_bytes)).offers
    except (OSError, ValidationError) as exc:
        raise ShopUnavailable() from exc


def calendar_end(now: datetime, period: str) -> datetime:
    midnight = now.astimezone(SHOP_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == 'day':
        return midnight + timedelta(days=1)
    if period == 'week':
        return midnight + timedelta(days=7 - midnight.weekday())
    return (midnight.replace(day=28) + timedelta(days=4)).replace(day=1)


def counters_for(code: str, user_id: int, offer: Offer, now: datetime) -> list[ShopCounter]:
    counters = [
        ShopCounter('stock', ShopHashs.stock(code), offer.stock),
        ShopCounter('per_user', ShopHashs.user(code, user_id), offer.per_user),
    ]
    for period in ('day', 'week', 'month'):
        expiry = int(calendar_end(now, period).timestamp())
        limit = offer.periods.get(period)
        counters.append(ShopCounter(period, ShopHashs.period(code, user_id, period, expiry), limit.quantity if limit else None, expiry))
    custom = offer.periods.get('custom')
    if custom:
        counters.append(ShopCounter('custom', ShopHashs.period(code, user_id, 'custom'), custom.quantity, seconds=custom.seconds))
    return counters


class ShopLogic(ItemLogic):
    async def buyer(self):
        user = await self.dao.user.query_by_user_id(self.user_id)
        if user is None:
            raise UserDontFind()
        return user

    async def sketches(self, offers):
        tags = set()
        for offer in offers:
            tags.add(offer.item)
            tags.update(offer.conditions.items)
            for price in offer.prices.values():
                tags.update(price)
        if not tags:
            return {}
        result = await self.dao.item_sketch.by_tags(tags)
        sketches = {sketch.tag: sketch for sketch in result}
        if missing := tags - sketches.keys():
            self.botlog.logger.error('Неизвестные предметы магазина', item_tags=sorted(missing))
            raise ShopUnavailable()
        return sketches

    async def blocked_by(self, offer, user, sketches, now):
        conditions = offer.conditions
        member = user.member
        beyonder = user.beyonder
        sequence = beyonder.seq if beyonder else None
        values = {
            'users': user.id,
            'paths': sequence.path.hash if sequence and sequence.path else None,
            'sequences': beyonder.seq_number if beyonder and (sequence or beyonder.ga_id) else None,
            'organizations': member.organ_id if member else None,
            'ranks': member.rank if member else None,
        }
        blocked = [
            name for name, value in values.items()
            if (allowed := getattr(conditions, name)) is not None and value not in allowed
        ]
        if user.is_ban:
            blocked.append('banned')
        if conditions.organ_member is not None and conditions.organ_member != (member is not None):
            blocked.append('organ_member')
        if conditions.beyonder is not None and conditions.beyonder != (beyonder is not None):
            blocked.append('beyonder')
        if conditions.alive is not None and conditions.alive != (not beyonder or not beyonder.is_die):
            blocked.append('alive')
        if (offer.starts_at and now < offer.starts_at) or (offer.ends_at and now >= offer.ends_at):
            blocked.append('sale_window')
        for tag, quantity in conditions.items.items():
            stacks = await self._item_stacks(user.inventory, sketches[tag].id)
            if sum(stack.quantity for stack in stacks) < quantity:
                blocked.append(f'item:{tag}')
        return blocked

    async def availability(self, code, offer, user, sketches, now):
        counters = [counter for counter in counters_for(code, user.id, offer, now) if counter.limit is not None]
        recorded = await self.store.shop.read(counters)
        remaining = {}
        resets_at = {}
        for counter, (count, expiry) in zip(counters, recorded, strict=True):
            remaining[counter.name] = max(0, counter.limit - count)
            if expiry := expiry or counter.expires_at:
                resets_at[counter.name] = datetime.fromtimestamp(expiry, timezone.utc)
        blocked = await self.blocked_by(offer, user, sketches, now)
        blocked.extend(name for name, amount in remaining.items() if not amount)
        return ShopAvailability(blocked_by=blocked, remaining=remaining, resets_at=resets_at)

    async def describe(self, code, offer, user, sketches, now):
        return ShopOffer(
            code=code,
            item=self.item_info(sketches[offer.item]),
            parameters=offer.parameters,
            prices={
                name: [self.item_info(sketches[tag], amount) for tag, amount in price.items()]
                for name, price in offer.prices.items()
                if user.member or ORGAN_POINTS_TAG not in price or len(offer.prices) == 1
            },
            availability=await self.availability(code, offer, user, sketches, now),
        )

    @staticmethod
    def select_offer(catalog, code):
        if code not in catalog:
            raise ShopOfferNotFound()
        return catalog[code]

    async def list_offers(self):
        catalog = await load_catalog()
        user = await self.buyer()
        sketches = await self.sketches(catalog.values())
        now = datetime.now(timezone.utc)
        return [await self.describe(code, offer, user, sketches, now) for code, offer in catalog.items()]

    async def offers_page(self, page: int, per_page: int) -> ShopOfferPage:
        catalog = await load_catalog()
        entries = list(catalog.items())
        pages = max(1, (len(entries) + per_page - 1) // per_page)
        page = min(page, pages - 1)
        entries = entries[page * per_page:(page + 1) * per_page]
        user = await self.buyer()
        sketches = await self.sketches(offer for _, offer in entries)
        now = datetime.now(timezone.utc)
        offers = [await self.describe(code, offer, user, sketches, now) for code, offer in entries]
        return ShopOfferPage(offers=offers, count=len(catalog), page=page, pages=pages)

    async def get_offer(self, code):
        offer = self.select_offer(await load_catalog(), code)
        return await self.describe(
            code, offer, await self.buyer(), await self.sketches([offer]), datetime.now(timezone.utc),
        )

    async def buy(self, code: str, query: ShopBuy):
        if not await self.dao.user.lock_inventories(self.user_id):
            raise UserDontFind()
        offer = self.select_offer(await load_catalog(), code)
        if query.quantity > 1 and not offer.parameters.allow_multiple:
            raise ShopPurchaseRejected(reason='multiple_purchase_disabled')
        user = await self.buyer()
        sketches = await self.sketches([offer])
        if query.price not in offer.prices:
            raise ShopPurchaseRejected(reason='unknown_price')
        now = datetime.now(timezone.utc)
        if blocked := await self.blocked_by(offer, user, sketches, now):
            raise ShopPurchaseRejected(reason=', '.join(blocked))
        if not user.member and ORGAN_POINTS_TAG in offer.prices[query.price]:
            raise ShopPurchaseRejected(reason='organ_member')
        paid = []
        debits = []
        for tag, amount in offer.prices[query.price].items():
            sketch = sketches[tag]
            total = amount * query.quantity
            stacks = await self._item_stacks(user.inventory, sketch.id)
            if sum(stack.quantity for stack in stacks) < total:
                raise ShopPurchaseRejected(reason=f'insufficient_item:{tag}')
            debits.append((stacks, total))
            paid.append(self.item_info(sketch, total))
        for stacks, total in debits:
            await self._take_items(stacks, total)
        if user.inventory is None:
            user.inventory = InventoryDB()
        await self.dao.flush()
        item = sketches[offer.item]
        stacks = await self._item_stacks(user.inventory, item.id)
        await self._credit_item(stacks, user.inventory.id, item.id, query.quantity, {})
        await self.dao.flush()
        result = ShopPurchase(code=code, item=self.item_info(item, query.quantity), paid=paid)

        counters = counters_for(code, user.id, offer, now)
        expiries = await self.store.shop.reserve(counters, query.quantity)
        if expiries[0] < 0:
            raise ShopPurchaseRejected(reason=counters[-expiries[0] - 1].name)
        self.dao.session.info.setdefault('after_rollback', []).append(
            partial(self.store.shop.release, counters, query.quantity, expiries),
        )
        return result
