# Указатель шаблонов

Модули сгруппированы по репозиторию и расположению в исходниках. Рядом с файлом перечислены объявленные в нём классы. Для специализированных классов используйте пример соответствующего слоя и исходный модуль для предметных правил.

[Инструкция по подключению](README.md)

## oldneal-core

### `app/api/depends`

[Зависимость FastAPI](core/snippets/dependency.py.tpl), [сессия в маршруте](core/app/api/endpoints/sample.py.tpl)

- [redis.py](../app/api/depends/redis.py)
- [session.py](../app/api/depends/session.py)

### `app/api/endpoints`

[Роутер и операции](core/app/api/endpoints/sample.py.tpl)

- [activity.py](../app/api/endpoints/activity.py)
- [beyonder.py](../app/api/endpoints/beyonder.py)
- [item.py](../app/api/endpoints/item.py)
- [logs.py](../app/api/endpoints/logs.py)
- [main.py](../app/api/endpoints/main.py)
- [newspaper.py](../app/api/endpoints/newspaper.py)
- [organ.py](../app/api/endpoints/organ.py)
- [player.py](../app/api/endpoints/player.py)
- [promocode.py](../app/api/endpoints/promocode.py)
- [question.py](../app/api/endpoints/question.py)
- [stats.py](../app/api/endpoints/stats.py)
- [wiki.py](../app/api/endpoints/wiki.py)

### `app/api`

[Middleware FastAPI](core/snippets/middleware.py.tpl)

- [midlwares.py](../app/api/midlwares.py) · `LogMidlware`

### `app/db`

[Модель](core/app/db/models/sample.py.tpl) и [декоратор сессии](core/snippets/session-task.py.tpl)

- [base.py](../app/db/base.py) · `Base`
- [decor.py](../app/db/decor.py)

### `app/db/dao`

[DAO](core/app/db/dao/sample.py.tpl) и его регистрация в [инструкции](README.md#core)

- [base.py](../app/db/dao/base.py) · `BaseDAO`
- [models.py](../app/db/dao/models.py) · `DAO` (сборка и совместимые импорты)
- [achievement.py](../app/db/dao/achievement.py) · `AchievementDAO`
- [advancement.py](../app/db/dao/advancement.py) · `AdvancementDAO`
- [answer_question.py](../app/db/dao/answer_question.py) · `AnswerQuestionDAO`
- [beyonder.py](../app/db/dao/beyonder.py) · `BeyonderDAO`
- [chat.py](../app/db/dao/chat.py) · `ChatDAO`
- [ds_server.py](../app/db/dao/ds_server.py) · `DsServerDAO`
- [ds_user.py](../app/db/dao/ds_user.py) · `DsUserDAO`
- [erudite.py](../app/db/dao/erudite.py) · `EruditeDAO`
- [great_ancient.py](../app/db/dao/great_ancient.py) · `GreatAncientDAO`
- [inventory.py](../app/db/dao/inventory.py) · `InventoryDAO`
- [item.py](../app/db/dao/item.py) · `ItemDAO`
- [item_sketch.py](../app/db/dao/item_sketch.py) · `ItemSketchDAO`
- [member.py](../app/db/dao/member.py) · `MemberDAO`
- [news_paper.py](../app/db/dao/news_paper.py) · `NewsPaperDAO`
- [organ.py](../app/db/dao/organ.py) · `OrganDAO`
- [organ_event.py](../app/db/dao/organ_event.py) · `OrganEventDAO`
- [path.py](../app/db/dao/path.py) · `PathDAO`
- [player.py](../app/db/dao/player.py) · `PlayerDAO`
- [promocode.py](../app/db/dao/promocode.py) · `PromoCodeDAO`
- [question.py](../app/db/dao/question.py) · `QuestionDAO`
- [reader.py](../app/db/dao/reader.py) · `ReaderDAO`
- [results_question.py](../app/db/dao/results_question.py) · `ResultsQuestionDAO`
- [sequence.py](../app/db/dao/sequence.py) · `SequenceDAO`
- [tg_chat.py](../app/db/dao/tg_chat.py) · `TgChatDAO`
- [tg_user.py](../app/db/dao/tg_user.py) · `TgUserDAO`
- [user.py](../app/db/dao/user.py) · `UserDAO`
- [user_metrics.py](../app/db/dao/user_metrics.py) · `UserMetricsDAO`
- [warehouse.py](../app/db/dao/warehouse.py) · `WarehouseDAO`
- [warehouse_access.py](../app/db/dao/warehouse_access.py) · `WarehouseAccessDAO`

### `app/db/metods`

[Операция с DAO и сессией](core/snippets/session-task.py.tpl)

- [check.py](../app/db/metods/check.py)
- [ping.py](../app/db/metods/ping.py)

### `app/db/models`

[Модель SQLAlchemy](core/app/db/models/sample.py.tpl) и [миграция](core/snippets/migration.py.tpl)

- [beyonder.py](../app/db/models/beyonder.py) · `SequenceDB`, `PathDB`, `GreatAncientDB`, `BeyonderDB`
- [item.py](../app/db/models/item.py) · `ItemSketchDB`, `ItemDB`, `InventoryDB`
- [main.py](../app/db/models/main.py) · `TgUserDB`, `TgChatDB`, `UserDB`, `ChatDB`
- [newspaper.py](../app/db/models/newspaper.py) · `NewsPaperDB`, `ReaderDB`
- [organ.py](../app/db/models/organ.py) · `OrganDB`, `MemberDB`
- [player.py](../app/db/models/player.py) · `PlayerDB`
- [promocode.py](../app/db/models/promocode.py) · `PromoCodeDB`, `PromoCodeRedemptionDB`, `PromoCodeItemDB`
- [question.py](../app/db/models/question.py) · `QuestionDB`, `AnswerQuestionDB`, `ResultsQuestionDB`, `EruditeDB`

### `app/exception`

[Доменная ошибка API](core/app/exception/sample.py.tpl) и [описание ответа](core/app/api/endpoints/sample.py.tpl)

- [__init__.py](../app/exception/__init__.py)
- [activity.py](../app/exception/activity.py) · `ActivityPointLimitError`
- [base.py](../app/exception/base.py) · `BaseException`, `PermissionException`, `ParametrValidationException`, `UserDontFind`, `DBError`, `RedisError`, `PageDontFindError`
- [beyonder.py](../app/exception/beyonder.py) · `BeyonderException`, `DontBeyonderException`, `ALreadyBeyonderException`, `UpseqNotComeException`, `SeqDontExistException`, `PathDontEnterException`, `SeqBusyException`, `HaveActivityPointsError`, `MethodActionFullStudyError`, `UpseqError`
- [item.py](../app/exception/item.py) · `ItemDontFindException`, `ItemQuantityException`, `ItemSelfTransferException`
- [logs.py](../app/exception/logs.py) · `LogsFilesException`, `DontExistCategoryException`, `DontHavePermissionException`, `DontLogFileException`
- [newspaper.py](../app/exception/newspaper.py) · `NewsPaperException`, `NewsPaperPermissioError`, `ExistNewsPaperError`, `ReaderError`, `AlreadyReaderError`, `NewsPaperHasOtherReadersError`
- [organ.py](../app/exception/organ.py) · `OrganException`, `DontMemberError`, `ALreadyMemberError`, `OrganPermissioError`, `OrganPermissionNewRankError`, `OrganPermissionPurposeRankError`, `InOneOrganError`, `ExistOrganError`, `HiddenOrganError`, `ClosenOrganError`, `ExistRankError`, `ALreadyOwnerError`, `DontEnterPurposeError`, `OrganHasOtherMembersError`
- [promocode.py](../app/exception/promocode.py) · `PromoCodeDontFindException`, `PromoCodeAlreadyExistsException`, `PromoCodeFundingException`, `PromoCodeTotalLimitException`, `PromoCodeUserLimitException`, `PromoCodeCooldownException`, `PromoCodeSettingsException`
- [question.py](../app/exception/question.py) · `QuestionDontFindException`, `AnswerDontFindException`, `QuestionAlreadyAnsweredException`, `QuestionDailyLimitException`
- [setting.py](../app/exception/setting.py) · `SettingException`, `ParametrValidateError`, `ChoisesValidateError`, `RankValidateError`, `ParametrExistError`
- [wiki.py](../app/exception/wiki.py) · `WikiException`, `DontSearchException`, `PathDontEnterFilterException`

### `app/logging`

[Структурированный лог](shared/snippets/logging.py.tpl)

- [base.py](../app/logging/base.py) · `BotLog`, `BotLogger`
- [files.py](../app/logging/files.py) · `LogFiles`
- [paths.py](../app/logging/paths.py) · `LogPaths`

### `app/logic`

[Доменная логика](core/app/logic/sample.py.tpl)

- [activity.py](../app/logic/activity.py) · `ActivityLogic`
- [base.py](../app/logic/base.py) · `BaseLogic`
- [beyonder.py](../app/logic/beyonder.py) · `BeyonderLogic`
- [item.py](../app/logic/item.py) · `ItemLogic`
- [main.py](../app/logic/main.py) · `MainLogic`
- [newspaper.py](../app/logic/newspaper.py) · `NewsPaperLogic`
- [organ.py](../app/logic/organ.py) · `OrganLogic`
- [player.py](../app/logic/player.py) · `PlayerLogic`
- [promocode.py](../app/logic/promocode.py) · `PromoCodeLogic`
- [question.py](../app/logic/question.py) · `QuestionLogic`
- [seq.py](../app/logic/seq.py) · `Sequence`
- [stats.py](../app/logic/stats.py) · `StatsLogic`
- [wiki.py](../app/logic/wiki.py) · `PathLogic`

### `app/logic/setting`

[Модель](core/snippets/setting.py.tpl) и [метаданные](core/snippets/setting-metadata.json.tpl)

- [__init__.py](../app/logic/setting/__init__.py)
- [base.py](../app/logic/setting/base.py) · `BaseSetting`
- [metadata.json](../app/logic/setting/metadata.json)
- [newspaper.py](../app/logic/setting/newspaper.py) · `NewsPaperSetting`
- [organ.py](../app/logic/setting/organ.py) · `OrganSetting`
- [user.py](../app/logic/setting/user.py) · `UserSetting`

### `app/redis`

[Redis-хранилище](shared/app/redis/sample.py.tpl)

- [activity.py](../app/redis/activity.py) · `ActivityHashs`, `ActivityStore`
- [base.py](../app/redis/base.py) · `BaseHashs`, `BaseStore`
- [message.py](../app/redis/message.py) · `MessageHashs`, `MessageStore`
- [question.py](../app/redis/question.py) · `QuestionHashs`, `QuestionStore`
- [store.py](../app/redis/store.py) · `Store`
- [user.py](../app/redis/user.py) · `UserHashs`, `UserStore`

### `app/service`

[Сервис Core](core/app/service/sample.py.tpl)

- [activity.py](../app/service/activity.py) · `ActivityService`
- [base.py](../app/service/base.py) · `BaseService`
- [beyonder.py](../app/service/beyonder.py) · `BeyonderService`
- [item.py](../app/service/item.py) · `ItemService`
- [logs.py](../app/service/logs.py) · `LogsService`
- [main.py](../app/service/main.py) · `MainService`
- [newspaper.py](../app/service/newspaper.py) · `NewsPaperService`
- [organ.py](../app/service/organ.py) · `OrganService`
- [player.py](../app/service/player.py) · `PlayerService`
- [promocode.py](../app/service/promocode.py) · `PromoCodeService`
- [question.py](../app/service/question.py) · `QuestionService`
- [stats.py](../app/service/stats.py) · `StatsService`
- [wiki.py](../app/service/wiki.py) · `PathService`

### `app`

[JSON-метаданные](core/snippets/setting-metadata.json.tpl). Загрузка выполняется в текущем модуле.

- [setting_metadata.py](../app/setting_metadata.py)

### `app/validate/api`

[Схемы ответов](core/app/validate/api/sample.py.tpl) и [DTO запроса](core/snippets/dto.py.tpl)

- [activity.py](../app/validate/api/activity.py)
- [base.py](../app/validate/api/base.py) · `BaseAPIValidate`, `BaseBody`, `TelegramBody`, `UserSettingValidate`, `AnswerUserBody`, `QueryUserUpdate`, `AnswerBaseBody`, `AnswerBody`, `BeyonderInfo`, `MemberInfo`, `ReaderInfo`, `AnswerBaseInfo`, `ForButtons`, `AnswerMain`, `AnswerLogFileNames`, `Page`, `AnswerUsersBody`, `ActivityPoints`, `AnswerActivityPoints`, `AnswerActivityPointsLimitReset`, `AnswerActivityPointsGlobalLimitReset`, `AnswerActivityPointsLimit`
- [beyonder.py](../app/validate/api/beyonder.py) · `Sequence`, `AnswerRedactSeq`, `TimeReplace`, `TimeRedact`, `AnswerTimeReplace`, `AnswerTimeRedact`, `AnswerBeyonderInfo`, `SequenceInfo`, `AnswerBeyonderSistemInfo`, `AnswerTimeInfo`, `AnswerBeyonderList`, `Point`, `Points`, `AnswerStudyMethodAction`
- [exception.py](../app/validate/api/exception.py) · `BaseExceptionResponse`
- [item.py](../app/validate/api/item.py) · `QueryItemChange`, `QueryItemTransfer`, `InventoryStackInfo`, `ItemInfo`, `AnswerItems`, `AnswerInventory`, `AnswerItemChange`
- [newspaper.py](../app/validate/api/newspaper.py) · `AnswerNewsPaperInfoBase`, `AnswerReaderInfo`, `NewsPaperInfo`, `AnswerNewsPaperInfo`, `AnswerNewsPaperInfoReaders`, `AnswerNewsPaperInfoDescription`, `AnswerAllNewsPaperInfo`, `AnswerRedactRank`, `AnswerNewsPaperSettingValues`, `AnswerNewsPaperSetting`, `AnswerNewsPaperGive`, `QueryNewsPaperSetting`, `QueryNewsPaperSettingDefault`
- [organ.py](../app/validate/api/organ.py) · `AnswerOrganInfoBase`, `AnswerMemberInfo`, `OrganInfo`, `AnswerOrganInfo`, `AnswerOrganInfoMembers`, `AnswerOrganInfoDescription`, `AnswerAllOrganInfo`, `AnswerRedactRank`, `AnswerRedactTitul`, `AnswerOrganSetting`, `AnswerOrganSettingValues`, `QueryOrganSetting`, `OrganSettingDefault`, `QueryOrganSettingDefault`, `AnswerOrganGive`
- [promocode.py](../app/validate/api/promocode.py) · `PromoCodeReward`, `QueryPromoCodeCreate`, `QueryPromoCodeSettings`, `QueryPromoCodeActivate`, `QueryPromoCodeExists`, `AnswerPromoCodeExists`, `PromoCodeItemInfo`, `PromoCodeInfo`, `AnswerPromoCodes`, `AnswerPromoCodeActivation`
- [question.py](../app/validate/api/question.py) · `QustionBase`, `QuestionCreate`, `QueryQuestionCreate`, `QuestionAnswerUpdate`, `QuestionUpdate`, `QueryQuestionUpdate`, `QuestionAnswer`, `Question`, `QuestionSummary`, `AnswerQuestionAnswer`, `AnswerQuestion`, `AnswerAllQuestions`, `AnswerMyQuestions`, `AnswerRandomQuestion`, `AnswerQuestionSearch`, `QuestionAnswerStatistics`, `AnswerQuestionStatistics`, `UserQuestionStatistics`, `AnswerUserQuestionStatistics`, `AnswerQuestionLimit`
- [stats.py](../app/validate/api/stats.py) · `AnswerAllStats`
- [user.py](../app/validate/api/user.py) · `AnswerUserSetting`, `AnswerUserSettingValues`, `QueryUserSetting`, `UserSettingDefault`, `QueryUserSettingDefault`
- [wiki.py](../app/validate/api/wiki.py) · `AnswerSeqInfo`, `AnswerPathInfo`, `AnswerGAInfo`, `AnswerSeqFullInfo`, `AnswerPathFullInfo`, `AnswerGAFullInfo`, `AnswerGroupInfo`, `AnswerSeqSearchInfo`, `AnswerPathSearchInfo`, `AnswerGASearchInfo`, `AnswerAllSeqInfo`, `AnswerAllPathInfo`, `AnswerAllGAInfo`, `AnswerAllGroupInfo`

### `app/validate/logic`

[Класс настроек](core/snippets/setting.py.tpl) и [его метаданные](core/snippets/setting-metadata.json.tpl)

- [base.py](../app/validate/logic/base.py) · `BaseLogicValidate`
- [setting.py](../app/validate/logic/setting.py) · `SettingDependency`, `SettingSubparameterMetadata`, `SettingParametrMetadata`, `SettingSubparameterValidate`, `SettingGroupMetadata`, `SettingParametrValidate`, `SettingGroupValidate`, `OrganSettingValidate`

### Корень

Точки входа, конфигурация и доменные константы. [Регистрация модуля](README.md#core).

- [config.py](../config.py) · `Settings`
- [dict_nealbot.py](../dict_nealbot.py)
- [run.py](../run.py)

## oldneal-tg

### `app/core`

Контракт и HTTP-клиент обновляются из OpenAPI по команде в `app/core/MANIFEST.md`. [Вызов клиента](telegram/app/logic/sample.py.tpl) и [расширение схемы](telegram/snippets/core-dto.py.tpl).

- [MANIFEST.md](../../oldneal-tg/app/core/MANIFEST.md)
- [__init__.py](../../oldneal-tg/app/core/__init__.py)
- [client.py](../../oldneal-tg/app/core/client.py)
- [config.py](../../oldneal-tg/app/core/config.py) · `Config`
- [pyproject.toml](../../oldneal-tg/app/core/pyproject.toml)
- [schemas.py](../../oldneal-tg/app/core/schemas.py)

### `app/exception`

[Исключение бота](telegram/snippets/exception.py.tpl)

- [activity.py](../../oldneal-tg/app/exception/activity.py) · `ActivityMessageTooShortError`, `ActivityLowDiversityError`, `ActivityCooldownError`, `ActivityDuplicateError`, `ActivityMessagePerRequestError`
- [args.py](../../oldneal-tg/app/exception/args.py) · `DurationFormatError`, `DataFormatError`, `DrinkPathNameError`, `SeqError`, `UserSearchValueError`, `UserSearchIdError`
- [base.py](../../oldneal-tg/app/exception/base.py) · `PythonError`, `BotError`, `PermissionError`, `ALienCallbackError`, `ButtonUnavailableError`, `CommandUnavailableError`, `RedisError`, `CoreError`, `CoreTimeoutError`, `JSONEnterError`
- [beyonder.py](../../oldneal-tg/app/exception/beyonder.py) · `BeyonderMethodActionPointsError`, `BeyonderMethodActionStateError`, `BeyonderUpseqError`
- [items.py](../../oldneal-tg/app/exception/items.py) · `ItemUnknownActionError`, `ItemCommandValueError`, `ItemCommandStateError`, `ItemTransferInputError`, `ItemTransferQuantityError`, `ItemTransferRecipientError`, `ItemTransferHiddenRecipientError`, `ItemTransferCommandError`, `ItemTransferSelectionError`
- [logs.py](../../oldneal-tg/app/exception/logs.py) · `LogsFilesException`, `DontExistCategoryException`, `DontHavePermissionException`, `DontLogFileException`
- [organ.py](../../oldneal-tg/app/exception/organ.py) · `ALreadyMemberError`, `OrganPermissioError`
- [promocode.py](../../oldneal-tg/app/exception/promocode.py) · `PromoCodeInputError`, `PromoCodePrivateChatError`, `PromoCodeNotFoundError`, `PromoCodeAlreadyExistsError`
- [question.py](../../oldneal-tg/app/exception/question.py) · `AnswerCorrectError`, `AnswerInCorrectError`, `QuestionBodyError`, `QuestionDifficultyError`, `QuestionAnswersError`, `QuestionExpiredError`, `QuestionPrivateChatError`, `QuestionModerationPermissionError`, `QuestionAnotherModerationError`, `QuestionModerationRequestError`, `QuestionModerationPendingError`, `QuestionModerationReasonError`

### `app/logging`

[Структурированный лог](shared/snippets/logging.py.tpl)

- [base.py](../../oldneal-tg/app/logging/base.py) · `BotLog`
- [files.py](../../oldneal-tg/app/logging/files.py) · `LogFiles`
- [paths.py](../../oldneal-tg/app/logging/paths.py) · `LogPaths`

### `app/logic`

[Обёртка вызова Core](telegram/app/logic/sample.py.tpl)

- [activity.py](../../oldneal-tg/app/logic/activity.py) · `ActivityLogic`
- [base.py](../../oldneal-tg/app/logic/base.py) · `BaseLogic`
- [beyonder.py](../../oldneal-tg/app/logic/beyonder.py) · `BeyonderLogic`
- [items.py](../../oldneal-tg/app/logic/items.py) · `ItemLogic`
- [main.py](../../oldneal-tg/app/logic/main.py) · `MainLogic`
- [news_paper.py](../../oldneal-tg/app/logic/news_paper.py) · `NewsPaperLogic`
- [organ.py](../../oldneal-tg/app/logic/organ.py) · `OrganLogic`
- [promocode.py](../../oldneal-tg/app/logic/promocode.py) · `PromoCodeLogic`
- [question.py](../../oldneal-tg/app/logic/question.py) · `QuestionLogic`
- [stats.py](../../oldneal-tg/app/logic/stats.py) · `StatsLogic`
- [tracker.py](../../oldneal-tg/app/logic/tracker.py) · `ActivityTracker`
- [utils.py](../../oldneal-tg/app/logic/utils.py)
- [wiki.py](../../oldneal-tg/app/logic/wiki.py) · `WikiLogic`

### `app/redis`

[Redis-хранилище](shared/app/redis/sample.py.tpl)

- [activity.py](../../oldneal-tg/app/redis/activity.py) · `ActivityHashs`, `ActivityStore`
- [base.py](../../oldneal-tg/app/redis/base.py) · `BaseHashs`, `BaseStore`
- [message.py](../../oldneal-tg/app/redis/message.py) · `MessageHashs`, `MessageStore`
- [question.py](../../oldneal-tg/app/redis/question.py) · `QuestionHashs`, `QuestionStore`
- [store.py](../../oldneal-tg/app/redis/store.py) · `Store`
- [user.py](../../oldneal-tg/app/redis/user.py) · `UserHashs`, `UserStore`

### `app/service`

[Сервис и сборка ответа](telegram/app/service/sample.py.tpl)

- [activity.py](../../oldneal-tg/app/service/activity.py) · `ActivityService`
- [base.py](../../oldneal-tg/app/service/base.py) · `BaseService`
- [beyonder.py](../../oldneal-tg/app/service/beyonder.py) · `BeyonderService`
- [help.py](../../oldneal-tg/app/service/help.py) · `HelpService`
- [items.py](../../oldneal-tg/app/service/items.py) · `ItemService`
- [main.py](../../oldneal-tg/app/service/main.py) · `MainService`
- [message.py](../../oldneal-tg/app/service/message.py) · `MessageSender`
- [news_paper.py](../../oldneal-tg/app/service/news_paper.py) · `NewsPaperAction`, `NewsPaperService`
- [organ.py](../../oldneal-tg/app/service/organ.py) · `OrganService`
- [promocode.py](../../oldneal-tg/app/service/promocode.py) · `PromoCodeService`
- [question.py](../../oldneal-tg/app/service/question.py) · `QuestionService`
- [stats.py](../../oldneal-tg/app/service/stats.py) · `StatsService`
- [utils.py](../../oldneal-tg/app/service/utils.py) · `RaiseErrorHandler`
- [wiki.py](../../oldneal-tg/app/service/wiki.py) · `WikiService`

### `app/tg/args`

[Аргумент telegram-click](telegram/snippets/args.py.tpl)

- [__init__.py](../../oldneal-tg/app/tg/args/__init__.py) · `Optionals`, `Requireds`
- [base.py](../../oldneal-tg/app/tg/args/base.py)
- [beyonder.py](../../oldneal-tg/app/tg/args/beyonder.py)
- [func.py](../../oldneal-tg/app/tg/args/func.py)
- [items.py](../../oldneal-tg/app/tg/args/items.py)
- [newspaper.py](../../oldneal-tg/app/tg/args/newspaper.py)
- [organ.py](../../oldneal-tg/app/tg/args/organ.py)
- [promocode.py](../../oldneal-tg/app/tg/args/promocode.py)
- [question.py](../../oldneal-tg/app/tg/args/question.py)
- [wiki.py](../../oldneal-tg/app/tg/args/wiki.py)

### `app/tg/buttons`

[Inline-клавиатура](telegram/app/tg/buttons/sample.py.tpl) и [rich-кнопка](telegram/snippets/rich-button.py.tpl)

- [activity.py](../../oldneal-tg/app/tg/buttons/activity.py) · `ActivityIKB`
- [base.py](../../oldneal-tg/app/tg/buttons/base.py) · `BotIKB`
- [beyonder.py](../../oldneal-tg/app/tg/buttons/beyonder.py) · `BeyonderIKB`
- [help.py](../../oldneal-tg/app/tg/buttons/help.py) · `HelpIKB`
- [items.py](../../oldneal-tg/app/tg/buttons/items.py) · `ItemIKB`
- [main.py](../../oldneal-tg/app/tg/buttons/main.py) · `MainIKB`
- [news_paper.py](../../oldneal-tg/app/tg/buttons/news_paper.py) · `NewsPaperIKB`
- [organ.py](../../oldneal-tg/app/tg/buttons/organ.py) · `OrganIKB`
- [promocode.py](../../oldneal-tg/app/tg/buttons/promocode.py) · `PromoCodeIKB`
- [question.py](../../oldneal-tg/app/tg/buttons/question.py) · `QuestionIKB`
- [stats.py](../../oldneal-tg/app/tg/buttons/stats.py) · `StatsIKB`
- [text.py](../../oldneal-tg/app/tg/buttons/text.py) · `TextKeyboardButton`, `TextKeyboardMarkup`
- [wiki.py](../../oldneal-tg/app/tg/buttons/wiki.py) · `WikiIKB`

### `app/tg/callback`

[CallbackData](telegram/app/tg/callback/sample.py.tpl)

- [back_values.py](../../oldneal-tg/app/tg/callback/back_values.py) · `BackValues`, `OrganBackValues`, `BeyonderBackValues`, `WikiBackValues`, `StatsBackValues`
- [base.py](../../oldneal-tg/app/tg/callback/base.py) · `BaseCall`, `MenuCall`, `BackCall`, `PageCall`, `CancelCall`, `MessageDeleteCall`, `AccertCancelCall`
- [beyonder.py](../../oldneal-tg/app/tg/callback/beyonder.py) · `BeyonderCall`, `BeyonderInfoCall`, `BeyonderBackCall`, `DrinkCall`, `BeyonderTimeInfoCall`, `BeyonderStudyMethodActionCall`, `BeyonderMethodActionBackCall`, `BeyonderUpSeqCall`, `KillCall`, `BeyonderListCall`, `BeyonderListPageCall`
- [help.py](../../oldneal-tg/app/tg/callback/help.py) · `HelpCall`, `CmdListCall`, `BeyonderSistemCall`
- [items.py](../../oldneal-tg/app/tg/callback/items.py) · `ItemInventoryCall`, `ItemInfoCall`, `ItemQuantityCall`, `ItemTransferCall`, `ItemTransferSelectCall`, `ItemTransferPageCall`, `ItemActionCall`, `ItemInventoryPageCall`, `ItemsPageCall`
- [main.py](../../oldneal-tg/app/tg/callback/main.py) · `MainCall`, `MainInfoCall`, `MainBackCall`, `MyStateCall`, `MainUsersCall`, `MainUsersSearchCall`, `MainUsersSearchFieldCall`, `MainUsersPageCall`, `MainUserInfoCall`, `MainUserDeleteCall`, `MainUserSettingsCall`, `MainUserSettingsRedactCall`, `MainUserSettingsDefaultCall`, `MainUserSettingsModeCall`, `MainUserSettingsGroupCall`, `MainUserSettingsGroupDefaultCall`, `MainUserSettingEditCall`
- [news_paper.py](../../oldneal-tg/app/tg/callback/news_paper.py) · `NewsPaperCall`, `NewsPaperSearchCall`, `NewsPaperCreateCall`, `NewsPaperMenuCall`, `NewsPaperPageCall`, `NewsPaperActionCall`, `ReaderCall`, `NewsPaperSubscribeCall`, `NewsPaperUnsubscribeCall`, `NewsPaperNotifyCall`, `NewsPaperCaptureCall`, `NewsPaperDeleteCall`, `NewsPaperMakeEditorCall`, `NewsPaperFireEditorCall`, `NewsPaperGiveCall`, `NewsPaperInfoCall`, `NewsPaperInfoDescCall`, `NewsPaperSettingsCall`, `NewsPaperSettingsRedactCall`, `NewsPaperSettingsModeCall`, `NewsPaperSettingsGroupCall`, `NewsPaperSettingsGroupDefaultCall`, `NewsPaperSettingEditCall`, `NewsPaperSettingsDefaultCall`
- [organ.py](../../oldneal-tg/app/tg/callback/organ.py) · `OrganCall`, `OrganBackCall`, `OrganPageCall`, `OrganInfoCall`, `OrganMemberPageCall`, `OrganInfoDescCall`, `OrganInfoMembersCall`, `OrganSettingParametrCall`, `OrganSettingGroupCall`, `OrganSettingGroupDefaultCall`, `OrganSettingModeCall`, `OrganSettingParametrDefaultCall`, `OrganSettingParametrBooleanCall`, `OrganSettingEditCall`, `OrganSettingRedactCall`, `OrganSettingSubparameterCall`, `OrganSettingCall`, `OrganMemberCall`, `OrganRankRedactCall`, `OrganTitulRedactCall`, `OrganTitulDeleteCall`, `OrganLoginCall`, `OrganCaptureCall`, `OrganDeleteCall`, `OrganSearchCall`, `OrganCreateCall`, `OrganMyCall`, `OrganExitCall`, `OrganKickCall`, `OrganGiveCall`
- [promocode.py](../../oldneal-tg/app/tg/callback/promocode.py) · `PromoCodeCall`
- [question.py](../../oldneal-tg/app/tg/callback/question.py) · `QuestionMenuCall`, `QuestionMineCall`, `QuestionRandomCall`, `QuestionRandomDifficultyCall`, `QuestionStartCreateCall`, `QuestionStartJsonCreateCall`, `QuestionEditCall`, `QuestionUserStatsCall`, `QuestionLimitsCall`, `QuestionLeaveQuizCall`, `QuestionCreateCall`, `QuestionSelectCall`, `QuestionQuizAnswerCall`, `QuestionModerationCall`, `PendingQuestionsRefreshCall`, `QuestionPageCall`
- [stats.py](../../oldneal-tg/app/tg/callback/stats.py) · `StatsCall`, `StatsBackCall`, `StatsPathsCall`, `StatsPageCall`
- [wiki.py](../../oldneal-tg/app/tg/callback/wiki.py) · `WikiCall`, `WikiBackCall`, `SeqCall`, `PathCall`, `GACall`, `GroupCall`, `WikiSearchCall`, `WikiMenuCall`, `PathsPageCall`, `GasPageCall`

### `app/tg/deep`

[Deep link](telegram/snippets/deep-link.py.tpl)

- [base.py](../../oldneal-tg/app/tg/deep/base.py) · `BaseDeep`, `MenuDeep`, `QuestionDeep`, `PromoCodeDeep`

### `app/tg/fsm`

[Состояние](telegram/snippets/fsm-state.py.tpl), [FSMUtils](telegram/snippets/fsm-utils.py.tpl) и [обработчик ввода](telegram/snippets/fsm-handler.py.tpl)

- [state.py](../../oldneal-tg/app/tg/fsm/state.py) · `MainState`, `OrganState`, `WikiState`, `StatsState`, `NewsPaperState`, `QuestionState`, `ItemState`, `BeyonderState`, `PromoCodeState`
- [utils.py](../../oldneal-tg/app/tg/fsm/utils.py) · `FSMUtils`, `MainFSM`, `BeyonderFSM`, `WikiFSM`, `OrganFSM`, `StatsFSM`, `NewsPaperFSM`, `QuestionFSM`, `ItemFSM`, `PromoCodeFSM`

### `app/tg/handlers`

[Роутер, команда и callback-обработчик](telegram/app/tg/handlers/sample.py.tpl)

- [activity.py](../../oldneal-tg/app/tg/handlers/activity.py)
- [base.py](../../oldneal-tg/app/tg/handlers/base.py)
- [beyonder.py](../../oldneal-tg/app/tg/handlers/beyonder.py)
- [help.py](../../oldneal-tg/app/tg/handlers/help.py)
- [items.py](../../oldneal-tg/app/tg/handlers/items.py)
- [main.py](../../oldneal-tg/app/tg/handlers/main.py)
- [news_paper.py](../../oldneal-tg/app/tg/handlers/news_paper.py)
- [organ.py](../../oldneal-tg/app/tg/handlers/organ.py)
- [promocode.py](../../oldneal-tg/app/tg/handlers/promocode.py)
- [question.py](../../oldneal-tg/app/tg/handlers/question.py)
- [stats.py](../../oldneal-tg/app/tg/handlers/stats.py)
- [wiki.py](../../oldneal-tg/app/tg/handlers/wiki.py)

### `app/tg`

[Middleware aiogram](telegram/snippets/middleware.py.tpl) и [метаданные настроек Core](core/snippets/setting-metadata.json.tpl)

- [middlewares.py](../../oldneal-tg/app/tg/middlewares.py) · `UserUpdateMiddleware`, `BotLogMessageMiddleware`, `BotLogCallbackQueryMiddleware`, `ExceptionMessageMiddleware`, `ExceptionCallbackQueryMiddleware`, `ServiceMiddleware`, `PrivateChatMiddleware`, `ButtonUnavailableMiddleware`, `CommandUnavailableMiddleware`
- [settings.py](../../oldneal-tg/app/tg/settings.py)

### `app/tg/text`

[Шаблон форматирования](telegram/app/tg/text/sample.py.tpl) и [чтение текстового файла](telegram/snippets/file-messages.py.tpl)

- [activity.py](../../oldneal-tg/app/tg/text/activity.py) · `ActivityText`
- [base.py](../../oldneal-tg/app/tg/text/base.py) · `Templates`, `BaseText`
- [beyonder.py](../../oldneal-tg/app/tg/text/beyonder.py) · `BeyonderText`
- [emodzi.py](../../oldneal-tg/app/tg/text/emodzi.py) · `Emodzi`
- [help.py](../../oldneal-tg/app/tg/text/help.py) · `HelpText`
- [items.py](../../oldneal-tg/app/tg/text/items.py) · `ItemText`
- [main.py](../../oldneal-tg/app/tg/text/main.py) · `MainText`
- [message.py](../../oldneal-tg/app/tg/text/message.py) · `MessageText`
- [news_paper.py](../../oldneal-tg/app/tg/text/news_paper.py) · `NewsPaperText`
- [organ.py](../../oldneal-tg/app/tg/text/organ.py) · `OrganText`
- [promocode.py](../../oldneal-tg/app/tg/text/promocode.py) · `PromoCodeText`
- [question.py](../../oldneal-tg/app/tg/text/question.py) · `QuestionText`
- [rich_example.html](../../oldneal-tg/app/tg/text/rich_example.html)
- [stats.py](../../oldneal-tg/app/tg/text/stats.py) · `StatsText`
- [utils.py](../../oldneal-tg/app/tg/text/utils.py) · `HTMLStripper`, `TextHTMLBase`, `TextHTML`
- [wiki.py](../../oldneal-tg/app/tg/text/wiki.py) · `PathText`, `GAText`, `WikiText`

### `app/tg/text/templates`

[Файл вариантов текста](telegram/snippets/message-variants.txt.tpl)

- [downseq.txt](../../oldneal-tg/app/tg/text/templates/downseq.txt)
- [drink.txt](../../oldneal-tg/app/tg/text/templates/drink.txt)
- [kill.txt](../../oldneal-tg/app/tg/text/templates/kill.txt)
- [upseq.txt](../../oldneal-tg/app/tg/text/templates/upseq.txt)

### `app/validate`

[DTO бота](telegram/snippets/dto.py.tpl) и [ответ сервиса](telegram/app/service/sample.py.tpl)

- [base.py](../../oldneal-tg/app/validate/base.py) · `BaseValidate`
- [text.py](../../oldneal-tg/app/validate/text.py) · `BaseTextValidate`, `UserTextValidate`, `RedactSeqTextValidate`
- [tg.py](../../oldneal-tg/app/validate/tg.py) · `AnswerBody`, `Answer`

### `app/validate/core`

[Локальное расширение DTO Core](telegram/snippets/core-dto.py.tpl)

- [__init__.py](../../oldneal-tg/app/validate/core/__init__.py) · `AnswerPathFullInfo`

### Корень

Точки входа и конфигурация. [Регистрация модуля](README.md#telegram).

- [config.py](../../oldneal-tg/config.py) · `Settings`
- [run.py](../../oldneal-tg/run.py)

## Ревизии Alembic

[Заготовка ревизии](core/snippets/migration.py.tpl) и [штатный шаблон Alembic](../alembic/script.py.mako). Текущая цепочка хранится в каталоге `alembic/versions/` репозитория Core.
