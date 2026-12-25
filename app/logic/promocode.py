from datetime import timedelta

from sqlalchemy.exc import IntegrityError

from app.db.models.item import InventoryDB
from app.db.models.promocode import PromoCodeDB, PromoCodeItemDB, PromoCodeRedemptionDB, PromoCodeBuffDB
from app.logic.item import ItemLogic
from app.logic.buff import BuffEngine
from app.validate.api.buff import BuffGrantInput
from app.logic.base import BaseLogic
from app.exception.base import PermissionException, UserDontFind
from app.exception.item import ItemDontFindException, ItemTransferUnavailableException
from app.exception.promocode import (
    PromoCodeDontFindException, PromoCodeAlreadyExistsException, PromoCodeFundingException,
    PromoCodeTotalLimitException, PromoCodeUserLimitException, PromoCodeCooldownException,
    PromoCodeSettingsException,
)
from app.validate.api.promocode import (
    AnswerPromoCodeActivation, AnswerPromoCodeExists, AnswerPromoCodes, PromoCodeInfo,
    QueryPromoCodeCreate, QueryPromoCodeSettings,
)


class PromoCodeLogic(BaseLogic):
    @staticmethod
    def _check_reward(sketch):
        parameters = ItemLogic.parameters(sketch)
        if not (parameters.transferable and parameters.promocode_allowed):
            raise ItemTransferUnavailableException(message='Этот предмет нельзя выдавать через промокоды')

    async def exists(self, code: str) -> AnswerPromoCodeExists:
        return AnswerPromoCodeExists(exists=await self.dao.promo_code.exists_by_code(code))

    async def info(self, promo_id: int) -> PromoCodeInfo:
        promo = await self.dao.promo_code.query_by_id(promo_id)
        if promo is None:
            raise PromoCodeDontFindException()
        return PromoCodeInfo.model_validate(promo)

    async def _lock_user(self):
        user = await self.dao.promo_code.lock_user(self.user_id)
        if user is None:
            raise UserDontFind()
        return user

    async def _promo(self, **filters):
        promo = await self.dao.promo_code.query_for_update(**filters)
        if promo is None:
            raise PromoCodeDontFindException()
        return promo

    async def create(self, query: QueryPromoCodeCreate) -> PromoCodeInfo:
        if query.buffs and not self.is_admin:
            raise PermissionException()
        buffs = []
        for buff in query.buffs:
            data = BuffGrantInput(**buff.model_dump(), scope='personal', target_id=self.user_id, source='promocode')
            _, magnitude = BuffEngine.validate_definition(data)
            buffs.append(PromoCodeBuffDB(**(buff.model_dump() | {'magnitude': magnitude})))
        async with self.dao.session.begin_nested():
            await self._lock_user()
            inventory = await self.dao.inventory.query_by_user_id(self.user_id) if query.items else None
            if query.items and inventory is None:
                raise PromoCodeFundingException(message='Инвентарь пуст')
            promo = PromoCodeDB(
                code=query.code, owner_id=self.user_id,
                total_activation_limit=query.total_activation_limit,
                total_activation_count=0,
                user_activation_limit=query.user_activation_limit,
                activation_cooldown_seconds=query.activation_cooldown_seconds,
                redemptions=[], items=[], buffs=buffs,
            )
            item_logic = ItemLogic(self.dao.session, self.user_id)
            for reward in sorted(query.items, key=lambda item: item.item_id):
                item = await self.dao.promo_code.query_inventory_item_for_update(
                    inventory.id, reward.item_id,
                )
                if item is None:
                    raise ItemDontFindException()
                if item.data.get('_item_state', {}).get('mode'):
                    raise PromoCodeSettingsException(message='Сначала выключите предмет')
                self._check_reward(await self.dao.item_sketch.query_by_id(item.sketch_id))
                reserved = reward.quantity * query.total_activation_limit
                if reserved > 2147483647:
                    raise PromoCodeSettingsException(message='Слишком большое количество предметов')
                promo.items.append(PromoCodeItemDB(
                    sketch_id=item.sketch_id, quantity=reward.quantity,
                    data=dict(item.data),
                ))
                await item_logic._change_item_quantity(
                    item, item.sketch_id, inventory.id, reserved, give=False,
                )
            self.dao.session.add(promo)
            try:
                await self.dao.session.flush()
            except IntegrityError as exc:
                if getattr(exc.orig, 'sqlstate', None) == '23505':
                    raise PromoCodeAlreadyExistsException() from exc
                raise
            result = PromoCodeInfo.model_validate(promo)
        self.botlog.promocode_create(
            promo.id, promo.code, self.user_id,
            settings=query.model_dump(exclude={'items', 'buffs', 'code'}),
            buffs=[buff.model_dump() for buff in result.buffs],
            items=[item.model_dump() for item in result.items],
        )
        return result

    async def list_owned(self, page: int | None = None, per_page: int = 5) -> AnswerPromoCodes:
        codes, count = await self.dao.promo_code.query_owned_paginated(
            self.user_id, page, per_page,
        )
        return AnswerPromoCodes(
            items=[PromoCodeInfo.model_validate(code) for code in codes],
            has_next=page is not None and (page + 1) * per_page < count,
            count=count,
            page=self.pagination(page, per_page, count),
            per_page=per_page,
        )

    async def settings_redact(self, promo_id: int, query: QueryPromoCodeSettings) -> PromoCodeInfo:
        async with self.dao.session.begin_nested():
            promo = await self._promo(id=promo_id)
            if promo.owner_id != self.user_id:
                raise PermissionException()
            changes = query.model_dump(exclude_unset=True)
            old_setting = {name: getattr(promo, name) for name in changes}
            if 'activation_cooldown_seconds' in changes and changes['activation_cooldown_seconds'] is None:
                raise PromoCodeSettingsException(message='Интервал должен быть числом секунд')
            if 'total_activation_limit' in changes:
                limit = changes['total_activation_limit']
                if limit is None or limit < promo.total_activation_count:
                    raise PromoCodeSettingsException(message='Лимит должен быть не меньше числа выполненных активаций')
                if promo.total_activation_limit is None:
                    raise PromoCodeSettingsException(message='Для промокода не задан оплаченный лимит')
                difference = limit - promo.total_activation_limit
                if difference:
                    await self._change_funding(promo, difference)
            for name, value in changes.items():
                setattr(promo, name, value)
            await self.dao.session.flush()
            result = PromoCodeInfo.model_validate(promo)
        if old_setting != changes:
            self.botlog.promocode_setting(
                promo.id, promo.code, self.user_id,
                old_setting=old_setting, new_setting=changes,
            )
        return result

    async def _change_funding(self, promo: PromoCodeDB, difference: int):
        if not promo.items:
            return
        await self._lock_user()
        inventory = await self.dao.inventory.query_by_user_id(self.user_id)
        if inventory is None:
            if difference > 0:
                raise PromoCodeFundingException(message='Инвентарь пуст')
            inventory = InventoryDB(user_id=self.user_id)
            self.dao.session.add(inventory)
            await self.dao.flush()
        item_logic = ItemLogic(self.dao.session, self.user_id)
        for reward in sorted(promo.items, key=lambda item: item.id):
            quantity = abs(difference) * reward.quantity
            if quantity > 2147483647:
                raise PromoCodeSettingsException(message='Слишком большое количество предметов')
            stacks = await self.dao.promo_code.query_reward_stacks_for_update(
                inventory.id, reward.sketch_id, reward.data,
            )
            if difference > 0:
                self._check_reward(reward.sketch)
                await item_logic._take_items(stacks, quantity)
            else:
                await item_logic._credit_item(
                    stacks, inventory.id, reward.sketch_id, quantity, reward.data,
                )
            await self.dao.flush()

    async def activate(self, code: str) -> AnswerPromoCodeActivation:
        async with self.dao.session.begin_nested():
            promo = await self._promo(code=code)
            await self._lock_user()
            count = promo.total_activation_count
            redemption = next((r for r in promo.redemptions if r.user_id == self.user_id), None)
            used = redemption.activation_count if redemption else 0
            if promo.total_activation_limit is None or count >= promo.total_activation_limit:
                raise PromoCodeTotalLimitException()
            if promo.user_activation_limit is not None and used >= promo.user_activation_limit:
                raise PromoCodeUserLimitException()
            now = await self.dao.promo_code.current_time()
            if redemption and now < redemption.last_activated_at + timedelta(seconds=promo.activation_cooldown_seconds):
                raise PromoCodeCooldownException()
            if not promo.items and not promo.buffs:
                raise PromoCodeFundingException()
            inventory = await self.dao.inventory.query_by_user_id(self.user_id) if promo.items else None
            if promo.items and inventory is None:
                inventory = InventoryDB(user_id=self.user_id)
                self.dao.session.add(inventory)
                await self.dao.session.flush()
            for reward in promo.items:
                self._check_reward(reward.sketch)
                stacks = await self.dao.promo_code.query_reward_stacks_for_update(
                    inventory.id, reward.sketch_id, reward.data,
                )
                await ItemLogic(self.dao.session, self.user_id)._credit_item(
                    stacks, inventory.id, reward.sketch_id, reward.quantity, reward.data,
                )
            engine = BuffEngine(self.dao.session)
            for reward in sorted(promo.buffs, key=lambda buff: buff.definition):
                await engine.grant(BuffGrantInput(
                    definition=reward.definition, scope='personal', target_id=self.user_id,
                    source=f'promocode:{promo.id}', magnitude=reward.magnitude,
                    duration_seconds=reward.duration_seconds, uses=reward.uses,
                ), actor_id=promo.owner_id)
            if redemption is None:
                redemption = PromoCodeRedemptionDB(
                    user_id=self.user_id, activation_count=1, last_activated_at=now,
                )
                promo.redemptions.append(redemption)
            else:
                redemption.activation_count += 1
                redemption.last_activated_at = now
            promo.total_activation_count += 1
            await self.dao.session.flush()
            item_logic = ItemLogic(self.dao.session, self.user_id)
            result = AnswerPromoCodeActivation(
                promo_code=PromoCodeInfo.model_validate(promo),
                items=[
                    item_logic.item_info(reward.sketch, reward.quantity)
                    for reward in promo.items
                ],
                activation_count=redemption.activation_count,
                last_activated_at=redemption.last_activated_at,
            )
        self.botlog.promocode_activate(
            promo.id, promo.code, self.user_id,
            owner_id=promo.owner_id,
            activation_count=result.activation_count,
            total_activation_count=result.promo_code.total_activation_count,
            last_activated_at=result.last_activated_at.isoformat(),
            items=[item.model_dump() for item in result.promo_code.items],
            buffs=[buff.model_dump() for buff in result.promo_code.buffs],
        )
        return result
