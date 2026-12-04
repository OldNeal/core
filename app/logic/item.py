from app.db.models.item import InventoryDB, ItemDB, ItemSketchDB
from app.exception.base import UserDontFind
from app.exception.item import ItemDontFindException, ItemQuantityException, ItemSelfTransferException
from app.logic.base import BaseLogic, with_user
from app.validate.api.item import (
    AnswerInventory,
    AnswerItemChange,
    AnswerItems,
    InventoryStackInfo,
    ItemInfo,
)

MAX_STACK_QUANTITY = 2_147_483_647


@with_user('inventory')
class ItemLogic(BaseLogic):
    def _item_info(self, sketch: ItemSketchDB, quantity: int | None = None):
        return ItemInfo(
            item_id=sketch.id,
            name=sketch.name,
            tag=sketch.tag,
            hash=sketch.hash,
            description=sketch.description,
            emodzi=sketch.emodzi,
            custom_emodzi_id=sketch.custom_emodzi_id,
            data=sketch.data,
            quantity=quantity,
        )

    async def list_items(self, page: int | None = None, per_page: int = 5):
        sketches, count = await self.dao.item_sketch.find_all_paginated(
            page=page,
            per_page=per_page,
        )
        return AnswerItems(
            items=[self._item_info(sketch) for sketch in sketches],
            page=self.pagination(page, per_page, count),
            count=count,
        )

    async def get_item(self, item_id: int):
        sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()
        return self._item_info(sketch)

    async def get_inventory_item(self, item_id: int):
        sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()

        user = await self.get_user(self.user_id, only_user=True)
        stacks = await self._item_stacks(user.inventory, sketch.id)
        item = self._item_info(sketch, sum(stack.quantity for stack in stacks))
        item.stacks = [InventoryStackInfo.model_validate(stack) for stack in stacks]
        return item

    async def inventory(self, page: int | None = None, per_page: int = 5):
        purpose = await self.get_user(self.purpose_user_id)
        inventory = purpose.inventory
        if inventory is None:
            items, count = [], 0
        else:
            items, count = await self.dao.item.query_inventory_paginated(
                inventory.id,
                page,
                per_page,
            )
        return AnswerInventory(
            user=self.return_query_body(self.user),
            purpose=self.return_query_body(purpose),
            items=[self._item_info(sketch, quantity) for sketch, quantity in items],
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
        stack = next((
            item for item in stacks
            if item.data == data and item.quantity + quantity <= MAX_STACK_QUANTITY
        ), None)
        _, item = await self._change_item_quantity(stack, sketch_id, inventory_id, quantity, give=True)
        if stack is None:
            item.data = dict(data)
            stacks.append(item)
        return item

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
            item=self._item_info(sketch, new_quantity),
        )

    async def give(self, item_id: int, quantity: int, *, notify_recipient: bool = True):
        return await self._change_item(item_id, quantity, give=True, notify_recipient=notify_recipient)

    async def take(self, item_id: int, quantity: int, *, notify_recipient: bool = True):
        return await self._change_item(item_id, quantity, give=False, notify_recipient=notify_recipient)

    async def transfer(self, item_id: int, quantity: int):
        if self.user_id == self.purpose_user_id:
            raise ItemSelfTransferException()
        if not await self.dao.user.lock_inventories(self.user_id, self.purpose_user_id):
            raise UserDontFind()
        sender = await self.get_user(self.user_id, only_user=True)
        recipient = await self.get_user(self.purpose_user_id)
        sketch = await self.dao.item_sketch.query_by_id(item_id)
        if sketch is None:
            raise ItemDontFindException()

        sender_stacks = await self._item_stacks(sender.inventory, sketch.id)
        taken = await self._take_items(sender_stacks, quantity)
        inventory = recipient.inventory
        if inventory is None:
            inventory = InventoryDB()
            recipient.inventory = inventory
            await self.dao.flush()

        recipient_stacks = await self._item_stacks(inventory, sketch.id)
        for stack, amount in taken:
            await self._credit_item(recipient_stacks, inventory.id, sketch.id, amount, stack.data)
        await self.dao.flush()
        new_quantity = sum(item.quantity for item in recipient_stacks)
        await self.store.message.save_item_transfer_notification(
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
        return AnswerItemChange(
            user=self.return_query_body(sender),
            purpose=self.return_query_body(recipient),
            item=self._item_info(sketch, new_quantity),
        )
