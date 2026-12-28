from app.exception.base import ParametrValidationException, PermissionException
from app.exception.beyonder import HaveActivityPointsError
from app.logic.action_catalog import ACTIONS, ITEM_HANDLERS, Action, item_actions
from app.logic.activity import ACTIVITY_POINTS_TAG
from app.logic.beyonder import BeyonderLogic
from app.logic.buff import BuffEngine, status
from app.logic.item import item_action_reason, special_action_reason
from app.validate.api.action import ActionInfo, AnswerAbilityBuff, AnswerAction, QueryAction
from app.validate.api.buff import BuffGrantInfo


def has_ability(user, action: Action) -> bool:
    character = user.beyonder
    return bool(
        character and not character.is_die and not character.ga_id
        and character.seq_number in action.sequences
        and (action.path_ids is None or character.seq.path_id in action.path_ids)
    )


class ActionLogic(BeyonderLogic):
    async def list_actions(self) -> list[ActionInfo]:
        user = await self.get_user(self.user_id)
        stacks = await user.inventory.awaitable_attrs.items if user.inventory else []
        balance = sum(stack.quantity for stack in stacks if stack.sketch.tag == ACTIVITY_POINTS_TAG)
        actions = []
        for code, action in ACTIONS.items():
            if action.source == 'ability' and not has_ability(user, action):
                continue
            reason = None
            if action.handler == 'meditate':
                if not user.madness_points:
                    reason = 'Нет очков безумия'
                elif balance < action.price:
                    reason = 'Недостаточно очков активности'
            elif action.handler == 'grant_buff':
                if balance < action.price:
                    reason = 'Недостаточно очков активности'
            elif not user.beyonder or user.beyonder.ga_id:
                reason = 'Требуется Потусторонний с Последовательностью'
            elif not user.beyonder.upseq_date or user.beyonder.upseq_date.total_seconds() <= 0:
                reason = 'Время до продвижения истекло'
            actions.append(ActionInfo(
                code=code, source=action.source, name=action.name, description=action.description,
                available=reason is None, reason=reason, price=action.price,
                min_points={'meditate': 1, 'study_method_action': 0}.get(action.handler),
            ))
        for stack in stacks:
            sketch = stack.sketch
            parameters = self.parameters(sketch)
            if not parameters.usable:
                continue
            for code, metadata in item_actions(sketch).items():
                if not isinstance(metadata, dict):
                    continue
                handler = metadata.get('handler', code)
                if handler not in ITEM_HANDLERS:
                    continue
                if handler == 'send_notification' and not (parameters.transferable and parameters.player_transfer_allowed):
                    continue
                reason = None if handler == 'send_notification' else item_action_reason(
                    stack, parameters, code, handler,
                )
                reason = reason or special_action_reason(user, handler, metadata)
                actions.append(ActionInfo(
                    code=code, source='item', name=metadata.get('button_text') or sketch.name,
                    description=metadata.get('description') or '', available=reason is None, reason=reason,
                    item_id=sketch.id, stack_id=stack.id, quantity=stack.quantity,
                    arguments=metadata.get('arguments') or {},
                ))
        return actions

    async def execute(self, query: QueryAction, request_id: str | None = None) -> AnswerAction:
        if request_id is None:
            return await self._execute_action(query)

        async def execute_once():
            result = await self._execute_action(query)
            return result.model_dump(mode='json')

        result = await BuffEngine(self.dao.session).run_once(
            self.user_id, request_id, query.code, query.model_dump(mode='json'), execute_once,
        )
        return AnswerAction.model_validate(result)

    async def _execute_action(self, query: QueryAction) -> AnswerAction:
        if query.item is not None:
            item = query.item
            if (query.points is not None or item.action not in (None, query.code)
                    or (item.purpose_user_id or self.user_id) != self.purpose_user_id):
                raise ParametrValidationException()
            result = await self.use(item.model_copy(update={'action': query.code}))
            return AnswerAction(code=query.code, source='item', result=result)

        action = ACTIONS.get(query.code)
        if action is None:
            raise ParametrValidationException()
        if action.handler == 'grant_buff' and query.points is not None:
            raise ParametrValidationException()
        if action.handler != 'grant_buff' and query.points is None:
            raise ParametrValidationException()
        if action.handler == 'meditate' and query.points == 0:
            raise ParametrValidationException()
        if action.source == 'ability':
            user = await self._lock_action_user()
            if not has_ability(user, action):
                raise PermissionException(message='Способность недоступна персонажу')
            if action.handler == 'grant_buff':
                result = await self._grant_ability(user, action)
            else:
                result = await self._apply_meditation(user, query.points, action.price)
        elif action.handler == 'meditate':
            result = await self.meditate(query.points)
        else:
            result = await self.study_method_action(query.points)
            if query.points == 0:
                result.points = (await self.info()).points
        return AnswerAction(code=query.code, source=action.source, result=result)

    async def _grant_ability(self, user, action: Action) -> AnswerAbilityBuff:
        stacks = await self._activity_stacks(user)
        balance = sum(stack.quantity for stack in stacks)
        if balance < action.price:
            raise HaveActivityPointsError()
        await self._take_items(stacks, action.price)
        data = action.buff.model_copy(update={'target_id': self.user_id})
        row = await BuffEngine(self.dao.session).grant(data, actor_id=self.user_id)
        return AnswerAbilityBuff(
            buff=BuffGrantInfo.model_validate({**row.model_dump(), 'revoked_at': row.revoked_at, 'status': status(row)}),
            spent=action.price, activity_points=balance - action.price,
        )
