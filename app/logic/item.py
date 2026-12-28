from app.constants import MAX_STACK_QUANTITY, ORGAN_POINTS_TAG
from datetime import timedelta
from functools import partial
from math import ceil

from fastapi import HTTPException
from pydantic import ValidationError

from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB
from app.db.models.buff import BuffGrantDB
from app.exception.base import ParametrValidationException, UserDontFind
from app.exception.item import (
    ItemDontFindException,
    ItemQuantityException,
    ItemSelfTransferException,
    ItemTransferUnavailableException,
    ItemUseUnavailableException,
)
from app.logic.action_catalog import item_actions
from app.logic.base import BaseLogic, with_user
from app.logic.buff import BuffEngine, as_utc, now, status
from app.logic.buff_catalog import CATALOG
from app.validate.api.buff import BuffGrantInput
from app.validate.api.item import (
    AnswerInventory,
    AnswerItemChange,
    AnswerItems,
    InventoryStackInfo,
    ItemInfo,
    ItemParameters,
    QueryItemUse,
    SendNotificationArguments,
)

MODE_HANDLERS = {'set_mode', 'disable_mode'}
CLARITY_COOLDOWN = timedelta(days=7)


def special_action_reason(user, handler, metadata):
    if handler == 'grant_buff' and metadata.get('scope') == 'organization' and not user.member:
        return 'Требуется членство в организации'
    if handler == 'reduce_madness':
        if not user.madness_points:
            return 'Нет очков безумия'
        if user.clarity_ready_at:
            ready_at = as_utc(user.clarity_ready_at)
            if ready_at > now():
                return f'Настой можно применить снова {ready_at:%d.%m.%Y в %H:%M} UTC'
    return None


def item_action_reason(stack, parameters, code, handler):
    if handler in MODE_HANDLERS or parameters.cooldown_seconds:
        if parameters.stackable or parameters.consumable or stack.quantity != 1:
            return 'Требуется отдельный многоразовый экземпляр'
    state = stack.data.get('_item_state', {})
    mode = state.get('mode')
    if handler == 'disable_mode':
        return None if mode else 'Предмет уже выключен'
    if handler == 'set_mode' and mode:
        return 'Режим уже включён' if mode == code else None
    if mode:
        return 'Сначала выключите предмет'
    seconds = ceil(state.get('ready_at', 0) - now().timestamp())
    if seconds > 0:
        return f'Перезарядка: ещё {seconds} с'
    return None


def resolve_item_action(actions: dict, action: str | None) -> str:
    if action is None:
        action = next(
            (tag for tag in ('restore_activity_limit', 'restore_question_limit', 'restore_llm_limit',
                             'send_notification', 'grant_buff', 'remove_buff') if tag in actions),
            None,
        )
        if action is None and len(actions) == 1:
            action = next(iter(actions))
    if action is None or not isinstance(actions.get(action), dict):
        raise ItemUseUnavailableException()
    return action


@with_user('inventory')
class ItemLogic(BaseLogic):
    @staticmethod
    def parameters(sketch: ItemSketchDB) -> ItemParameters:
        return ItemParameters.model_validate(getattr(sketch, 'parameters', None) or {})

    @staticmethod
    def item_info(sketch: ItemSketchDB, quantity: int | None = None):
        return ItemInfo(
            item_id=sketch.id,
            name=sketch.name,
            tag=sketch.tag,
            hash=sketch.hash,
            description=sketch.description,
            emodzi=sketch.emodzi,
            custom_emodzi_id=sketch.custom_emodzi_id,
            data=sketch.data,
            actions=item_actions(sketch),
            parameters=ItemLogic.parameters(sketch),
            quantity=quantity,
        )

    async def list_items(self, page: int | None = None, per_page: int = 5, search: str | None = None):
        sketches, count = await (self.dao.item_sketch.search_paginated(search, page, per_page) if search
                                 else self.dao.item_sketch.find_all_paginated(page=page, per_page=per_page))
        return AnswerItems(
            items=[self.item_info(sketch) for sketch in sketches],
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def get_item(self, item_id: int):
        sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()
        return self.item_info(sketch)

    async def get_inventory_item(self, item_id: int):
        sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()

        user = await self.get_user(self.user_id, only_user=True)
        stacks = await self._item_stacks(user.inventory, sketch.id)
        item = self.item_info(sketch, sum(stack.quantity for stack in stacks))
        item.stacks = [InventoryStackInfo.model_validate(stack) for stack in stacks]
        return item

    async def inventory(self, page: int | None = None, per_page: int = 5, search: str | None = None):
        purpose = await self.get_user(self.purpose_user_id)
        inventory = purpose.inventory
        if inventory is None:
            items, count = [], 0
        else:
            items, count = await self.dao.item.query_inventory_paginated(
                inventory.id,
                page,
                per_page,
                search,
            )
        return AnswerInventory(
            user=self.return_query_body(self.user),
            purpose=self.return_query_body(purpose),
            items=[self.item_info(sketch, quantity) for sketch, quantity in items],
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def _change_item_quantity(self, item: ItemDB | None, sketch_id: int, inventory_id: int, quantity: int, give: bool):
        quantity = abs(quantity)
        if give:
            if item is None:
                item = ItemDB(
                    sketch_id=sketch_id,
                    inventory_id=inventory_id,
                    quantity=quantity,
                )
                self.dao.session.add(item)
                new_quantity = quantity
            else:
                item.quantity += quantity
                new_quantity = item.quantity
        else:
            available = item.quantity if item is not None else 0
            if available < quantity:
                raise ItemQuantityException(
                    quantity=quantity,
                    available=available,
                )
            new_quantity = available - quantity
            if not new_quantity and (item.data or {}).get('_item_state', {}).get('mode'):
                sketch = await self.dao.item_sketch.query_by_id(sketch_id)
                await self._disable_mode(item, self.parameters(sketch))
            if new_quantity:
                item.quantity = new_quantity
            else:
                await self.dao.session.delete(item)
        return new_quantity, item

    async def _item_stacks(self, inventory: InventoryDB | None, sketch_id: int):
        if inventory is None:
            return []
        return await self.dao.item.query_stacks(inventory.id, sketch_id)

    async def _take_items(self, stacks: list[ItemDB], quantity: int):
        available = sum(item.quantity for item in stacks)
        if available < quantity:
            raise ItemQuantityException(quantity=quantity, available=available)
        taken = []
        remaining = quantity
        for item in stacks:
            if remaining == 0:
                break
            amount = min(item.quantity, remaining)
            if amount > 0:
                await self._change_item_quantity(item, item.sketch_id, item.inventory_id, amount, give=False)
                taken.append((item, amount))
                remaining -= amount
        return taken

    async def _credit_item(
        self, stacks: list[ItemDB], inventory_id: int, sketch_id: int, quantity: int, data: dict,
    ):
        sketch = await self.dao.item_sketch.query_by_id(sketch_id)
        if not self.parameters(sketch).stackable:
            if quantity > 10000:
                raise ParametrValidationException(message='За одну операцию можно добавить не более 10000 нестакаемых предметов')
            for _ in range(quantity):
                _, item = await self._change_item_quantity(None, sketch_id, inventory_id, 1, give=True)
                item.data = dict(data)
                stacks.append(item)
            return item
        stack = next((
            item for item in stacks
            if item.data == data and item.quantity + quantity <= MAX_STACK_QUANTITY
        ), None)
        _, item = await self._change_item_quantity(stack, sketch_id, inventory_id, quantity, give=True)
        if stack is None:
            item.data = dict(data)
            stacks.append(item)
        return item

    async def move_stacks(
        self, source: InventoryDB | None, target: InventoryDB, sketch_id: int, quantity: int,
    ) -> int:
        """Перенести предметы после блокировки обоих владельцев инвентарей."""
        sender_stacks = await self._item_stacks(source, sketch_id)
        taken = await self._take_items(sender_stacks, quantity)
        recipient_stacks = await self._item_stacks(target, sketch_id)
        for stack, amount in taken:
            await self._credit_item(recipient_stacks, target.id, sketch_id, amount, stack.data)
        await self.dao.flush()
        return sum(item.quantity for item in recipient_stacks)

    async def _change_item(
        self, item_id: int, quantity: int, give: bool, *, notify_recipient: bool,
    ):
        self.check_permission()
        if not await self.dao.user.lock_inventories(self.purpose_user_id):
            raise UserDontFind()
        user = await self.get_user(self.user_id, only_user=True)
        purpose = await self.dao.user.query_by_user_id(self.purpose_user_id)
        if purpose is None:
            raise UserDontFind()
        sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()

        if give and sketch.tag == ORGAN_POINTS_TAG:
            raise ItemTransferUnavailableException(message='Очки организации выдаются только на склад')
        inventory = purpose.inventory
        if inventory is None:
            if not give:
                raise ItemQuantityException(quantity=quantity, available=0)
            inventory = InventoryDB()
            purpose.inventory = inventory
            await self.dao.flush()

        stacks = await self._item_stacks(inventory, sketch.id)
        previous_quantity = sum(item.quantity for item in stacks)
        if give:
            await self._credit_item(stacks, inventory.id, sketch.id, quantity, {})
        else:
            await self._take_items(stacks, quantity)
        new_quantity = previous_quantity + (quantity if give else -quantity)

        await self.dao.flush()
        if notify_recipient:
            await self.store.message.save_item_notification(
                action='give' if give else 'take',
                tg_id=purpose.tg_id,
                ds_id=purpose.ds_id,
                user_id=purpose.id,
                item_id=sketch.id,
                quantity=quantity,
                remaining=new_quantity,
                settings=purpose.setting,
                item_name=sketch.name,
                item_emodzi=sketch.emodzi,
            )
        return AnswerItemChange(
            user=self.return_query_body(user),
            purpose=self.return_query_body(purpose),
            item=self.item_info(sketch, new_quantity),
        )

    async def give(self, item_id: int, quantity: int, *, notify_recipient: bool = True):
        return await self._change_item(item_id, quantity, give=True, notify_recipient=notify_recipient)

    async def take(self, item_id: int, quantity: int, *, notify_recipient: bool = True):
        return await self._change_item(item_id, quantity, give=False, notify_recipient=notify_recipient)

    async def transfer(self, item_id: int, quantity: int):
        return await self._transfer(item_id, quantity)

    async def use(self, query: QueryItemUse, request_id: str | None = None):
        sketch = await self.dao.item_sketch.query_by_id(query.item_id)
        if sketch is None:
            raise ItemDontFindException()
        if not self.parameters(sketch).usable:
            raise ItemUseUnavailableException()
        actions = item_actions(sketch)
        action = resolve_item_action(actions, query.action)
        metadata = actions[action]
        handler = metadata.get('handler', action)
        if handler in MODE_HANDLERS or handler in ('grant_buff', 'remove_buff', 'reduce_madness'):
            if handler in MODE_HANDLERS and query.action is None:
                query = query.model_copy(update={'action': action})
            if request_id is None:
                return await self._use_buff(sketch, query, metadata, handler)

            async def consume():
                result = await self._use_buff(sketch, query, metadata, handler)
                return result.model_dump(mode='json')

            result = await BuffEngine(self.dao.session).run_once(
                self.user_id, request_id, handler, query.model_dump(mode='json'), consume,
            )
            return AnswerItemChange.model_validate(result)
        if handler == 'restore_activity_limit':
            points = metadata.get('points')
            if type(points) is not int or points <= 0:
                raise ItemUseUnavailableException()
            return await self._eat(sketch, query.stack_id, points, query.quantity)
        if handler == 'restore_question_limit':
            return await self._restore_question_limit(sketch, query.stack_id, query.quantity)
        if handler == 'restore_llm_limit':
            return await self._restore_llm_limit(sketch, query.stack_id, query.quantity)
        if handler == 'send_notification':
            if query.purpose_user_id is None:
                raise ParametrValidationException(message='Укажите получателя письма в purpose_user_id')
            return await self._transfer(query.item_id, query.quantity, use=query, sketch=sketch)
        raise ItemUseUnavailableException()

    async def _use_buff(self, sketch, query, metadata, handler):
        engine = BuffEngine(self.dao.session)
        if handler in MODE_HANDLERS:
            return await self._switch_mode(sketch, query, metadata, handler, engine)
        if handler == 'reduce_madness' or (handler == 'grant_buff' and metadata.get('scope') == 'organization'):
            return await self._use_special_item(sketch, query, metadata, handler, engine)
        result = await self._consume_self(sketch, query.stack_id, query.quantity)
        if handler == 'grant_buff':
            try:
                data = BuffGrantInput(
                    definition=metadata['definition'], scope='personal',
                    target_id=self.user_id, source=(
                        f'item:{sketch.id}' if ItemLogic.parameters(sketch).stackable
                        else f'item:{sketch.id}:{query.stack_id}'
                    ),
                    magnitude=metadata.get('magnitude'),
                    duration_seconds=metadata.get('duration_seconds'), uses=metadata.get('uses'),
                )
            except (KeyError, ValidationError) as exc:
                raise ItemUseUnavailableException() from exc
            await engine.grant(data, actor_id=self.user_id, quantity=query.quantity)
        else:
            count = metadata.get('count', 1)
            kind = metadata.get('kind')
            definitions = metadata.get('definitions')
            if type(count) is not int or count < 1 or kind not in (None, 'buff', 'debuff'):
                raise ItemUseUnavailableException()
            if definitions is not None and (
                not isinstance(definitions, list) or not all(isinstance(key, str) for key in definitions)
            ):
                raise ItemUseUnavailableException()
            rows = await engine.dao.personal_grants(self.user_id, now())
            candidates = [r for r in rows if r.definition in CATALOG
                and not r.source.startswith('item-mode:')
                and CATALOG[r.definition].system_source is None
                and (kind is None or CATALOG[r.definition].kind == kind)
                and (definitions is None or r.definition in definitions)]
            if not candidates:
                raise ItemUseUnavailableException(message='Нет подходящих эффектов для удаления')
            if len(candidates) <= count * (query.quantity - 1):
                raise ItemUseUnavailableException(message='Слишком много предметов для снятия этих эффектов')
            for row in candidates[:count * query.quantity]:
                await engine.revoke(row.id)
        return result

    async def _use_special_item(self, sketch, query, metadata, handler, engine):
        if handler == 'reduce_madness' and query.quantity != 1:
            raise ItemUseUnavailableException(message='За раз можно выпить только один настой')
        user, stacks, stack = await self._owned_stack(sketch, query.stack_id, query.quantity, refresh=True)
        parameters = self.parameters(sketch)
        reason = item_action_reason(stack, parameters, query.action, handler)
        reason = reason or special_action_reason(user, handler, metadata)
        if reason:
            raise ItemUseUnavailableException(message=reason)
        if not parameters.consumable:
            raise ItemUseUnavailableException()

        if handler == 'reduce_madness':
            from app.logic.beyonder_madness import sync_stage

            user.madness_points = max(0, user.madness_points - 5)
            user.clarity_ready_at = now() + CLARITY_COOLDOWN
            await sync_stage(engine, user)
        else:
            try:
                data = BuffGrantInput(
                    definition=metadata['definition'], scope='organization', target_id=user.member.organ_id,
                    source=f'item:{sketch.id}', duration_seconds=metadata['duration_seconds'],
                    magnitude=metadata.get('magnitude'),
                )
                await engine.grant(data, actor_id=self.user_id, quantity=query.quantity)
            except (KeyError, ValidationError) as exc:
                raise ItemUseUnavailableException() from exc
            except HTTPException as exc:
                raise ItemUseUnavailableException(message=exc.detail) from exc
        remaining = sum(item.quantity for item in stacks) - query.quantity
        await self._take_items([stack], query.quantity)
        await self.dao.flush()
        return self._item_result(user, sketch, remaining)

    async def _owned_stack(self, sketch, stack_id, quantity, *, refresh=False):
        if self.purpose_user_id != self.user_id:
            raise ItemUseUnavailableException(message='Предмет можно использовать только на себе')
        if not await self.dao.user.lock_inventories(self.user_id):
            raise UserDontFind()
        if refresh:
            # The user may have been loaded before waiting for the inventory lock.
            user = await self.dao.user.query_by_user_id(self.user_id, populate_existing=True)
            if user is None:
                raise UserDontFind()
        else:
            user = await self.get_user(self.user_id, only_user=True)
        stacks = await self._item_stacks(user.inventory, sketch.id)
        stack = next((stack for stack in stacks if stack.id == stack_id), None)
        if stack is None:
            raise ItemDontFindException()
        if stack.quantity < quantity:
            raise ItemQuantityException(quantity=quantity, available=stack.quantity)
        return user, stacks, stack

    def _item_result(self, user, sketch, remaining, stack=None):
        body = self.return_query_body(user)
        item = self.item_info(sketch, remaining)
        if stack is not None:
            item.stacks = [InventoryStackInfo.model_validate(stack)]
        return AnswerItemChange(user=body, purpose=body, item=item)

    async def _disable_mode(self, stack, parameters):
        state = stack.data['_item_state']
        grant = await self.dao.session.get(BuffGrantDB, state['grant_id'], with_for_update=True)
        if grant is not None and grant.source == f'item-mode:{stack.id}' and status(grant) == 'active':
            await BuffEngine(self.dao.session).revoke(grant.id, item_mode=True)
        ready_at = now().timestamp() + parameters.cooldown_seconds
        stack.data = {**stack.data, '_item_state': {'ready_at': ready_at}}

    async def _switch_mode(self, sketch, query, metadata, handler, engine):
        user, stacks, stack = await self._owned_stack(sketch, query.stack_id, query.quantity)
        parameters = self.parameters(sketch)
        reason = item_action_reason(stack, parameters, query.action, handler)
        if reason:
            raise ItemUseUnavailableException(message=reason)
        if handler == 'disable_mode':
            await self._disable_mode(stack, parameters)
        else:
            try:
                data = BuffGrantInput(
                    definition=metadata['definition'], scope='personal', target_id=self.user_id,
                    source=f'item-mode:{stack.id}', magnitude=metadata.get('magnitude'),
                )
            except (KeyError, ValidationError) as exc:
                raise ItemUseUnavailableException() from exc
            definition, _ = engine.validate_definition(data)
            if definition.kind != 'buff' or metadata.get('uses') is not None or metadata.get('duration_seconds') is not None:
                raise ItemUseUnavailableException(message='Для режима нужен постоянный бафф')
            if stack.data.get('_item_state', {}).get('mode'):
                await self._disable_mode(stack, parameters)
            grant = await engine.grant(data, actor_id=self.user_id)
            stack.data = {**stack.data, '_item_state': {'mode': query.action, 'grant_id': grant.id}}
        await self.dao.flush()
        return self._item_result(user, sketch, sum(item.quantity for item in stacks), stack)

    async def _consume_self(self, sketch: ItemSketchDB, stack_id: int, quantity: int):
        user, stacks, stack = await self._owned_stack(sketch, stack_id, quantity)
        remaining = sum(item.quantity for item in stacks)
        parameters = self.parameters(sketch)
        if parameters.cooldown_seconds or getattr(stack, 'data', {}).get('_item_state'):
            reason = item_action_reason(stack, parameters, None, None)
            if reason:
                raise ItemUseUnavailableException(message=reason)
        if parameters.cooldown_seconds:
            ready_at = now().timestamp() + parameters.cooldown_seconds
            stack.data = {**stack.data, '_item_state': {'ready_at': ready_at}}
        if parameters.consumable:
            remaining -= quantity
            await self._take_items([stack], quantity)
        await self.dao.flush()
        return self._item_result(user, sketch, remaining, stack if parameters.cooldown_seconds else None)

    async def _eat(self, sketch: ItemSketchDB, stack_id: int, points: int, quantity: int):
        result = await self._consume_self(sketch, stack_id, quantity)
        restored = await self.store.activity.restore_activity_points_limit(self.user_id, points, quantity)
        if not restored:
            raise ItemUseUnavailableException(message='Лимит очков за сообщения ещё не израсходован')
        self.dao.session.info.setdefault('after_rollback', []).append(
            partial(self.store.activity.reverse_activity_points_restore, self.user_id, restored),
        )
        return result

    async def _restore_llm_limit(self, sketch: ItemSketchDB, stack_id: int, quantity: int):
        result = await self._consume_self(sketch, stack_id, quantity)
        key = await self.store.llm_quota.grant_bonus(self.user_id, quantity)
        self.dao.session.info.setdefault('after_rollback', []).append(
            partial(self.store.llm_quota.reverse_bonus, key, quantity),
        )
        return result

    async def _restore_question_limit(self, sketch: ItemSketchDB, stack_id: int, quantity: int):
        result = await self._consume_self(sketch, stack_id, quantity)
        key = await self.store.question.restore_question_attempt(self.user_id, quantity)
        if key is None:
            raise ItemUseUnavailableException(message='Сегодня ещё не потрачено ни одной попытки ответа')
        self.dao.session.info.setdefault('after_rollback', []).append(
            partial(self.store.question.reverse_question_attempt_restore, key, quantity),
        )
        return result

    async def _transfer(
        self,
        item_id: int,
        quantity: int,
        *,
        use: QueryItemUse | None = None,
        sketch: ItemSketchDB | None = None,
    ):
        if self.user_id == self.purpose_user_id:
            raise ItemSelfTransferException()
        if not await self.dao.user.lock_inventories(self.user_id, self.purpose_user_id):
            raise UserDontFind()
        sender = await self.get_user(self.user_id, only_user=True)
        recipient = await self.get_user(self.purpose_user_id)
        if sketch is None:
            sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()
        if not (self.parameters(sketch).transferable and self.parameters(sketch).player_transfer_allowed):
            raise ItemTransferUnavailableException()
        if use is not None:
            try:
                arguments = SendNotificationArguments.model_validate(use.arguments)
            except ValidationError as exc:
                raise ParametrValidationException(
                    message='Укажите текст письма в arguments.text (от 1 до 4000 символов)',
                ) from exc

        inventory = recipient.inventory
        if inventory is None:
            inventory = InventoryDB()
            recipient.inventory = inventory
            await self.dao.flush()

        if use is None:
            new_quantity = await self.move_stacks(sender.inventory, inventory, sketch.id, quantity)
        else:
            sender_stacks = await self._item_stacks(sender.inventory, sketch.id)
            stack = next((stack for stack in sender_stacks if stack.id == use.stack_id), None)
            if stack is None:
                raise ItemDontFindException()
            await self._take_items([stack], quantity)
            recipient_stacks = await self._item_stacks(inventory, sketch.id)
            await self._credit_item(
                recipient_stacks, inventory.id, sketch.id, quantity, {**stack.data, 'text': arguments.text},
            )
            await self.dao.flush()
            new_quantity = sum(item.quantity for item in recipient_stacks)

        notification = partial(
            self.store.message.save_item_transfer_notification,
            tg_id=recipient.tg_id,
            ds_id=recipient.ds_id,
            user_id=recipient.id,
            sender_id=sender.id,
            sender_name=sender.name,
            item_id=sketch.id,
            quantity=quantity,
            remaining=new_quantity,
            settings=recipient.setting,
            item_name=sketch.name,
            item_emodzi=sketch.emodzi,
        )
        if use is None:
            await notification()
        else:
            self.dao.session.info.setdefault('after_commit', []).append(
                partial(notification, letter_text=arguments.text),
            )
        return AnswerItemChange(
            user=self.return_query_body(sender),
            purpose=self.return_query_body(recipient),
            item=self.item_info(sketch, new_quantity),
        )
