from .account_link import (
    AccountLinkPlatformMissingError,
    AccountLinkRecipientNotFoundError,
    AccountLinkRateLimitExceededError,
    AccountLinkAlreadyPendingError,
    AccountLinkAlreadyLinkedError,
    AccountLinkAccountBannedError,
    AccountLinkAchievementDataError,
    AccountLinkCodesBlockedError,
    AccountLinkNotFoundError,
    AccountLinkClosedError,
    AccountLinkExpiredError,
    AccountLinkBusyError,
    AccountLinkUnexpectedCodeError,
    AccountLinkNotReadyError,
    AccountLinkRecipientChangedError,
    AccountLinkCodeRequiredError,
    AccountLinkConfirmationRequiredError,
    AccountLinkInvalidCodeError,
    AccountLinkDiscordOwnerChangedError,
    AccountLinkInitiatorNotFoundError,
    AccountLinkAccountNotFoundError,
    AccountLinkAccountsChangedError,
    AccountLinkRecipientRequiredError,
    AccountLinkWrongPlatformError,
)
from .promocode import (
    PromoCodeDontFindException,
    PromoCodeAlreadyExistsException,
    PromoCodeFundingException,
    PromoCodeTotalLimitException,
    PromoCodeUserLimitException,
    PromoCodeCooldownException,
    PromoCodeSettingsException,
)
from .base import PermissionException, BaseException, BaseExceptionResponse, UserDontFind, DBError, RedisError
from .beyonder import PathDontEnterException, UpseqError, SeqBusyException, UpseqNotComeException, DontBeyonderException, ALreadyBeyonderException, SeqDontExistException, MethodActionFullStudyError, HaveActivityPointsError
from .wiki import DontSearchException, PathDontEnterFilterException
from .question import (
    QuestionDontFindException,
    AnswerDontFindException,
    QuestionAlreadyAnsweredException,
    QuestionDailyLimitException,
)
from .item import ItemDontFindException, ItemQuantityException, ItemSelfTransferException, ItemUseUnavailableException, ItemTransferUnavailableException
from .organ import DontMemberError, ALreadyOwnerError, DontEnterPurposeError, ExistRankError, ExistOrganError, InOneOrganError, ALreadyMemberError, OrganPermissioError, OrganPermissionNewRankError, OrganPermissionPurposeRankError, ClosenOrganError, HiddenOrganError, OrganHasOtherMembersError
from .organ import (
    OrganInvitationAlreadyExistsError,
    OrganInvitationNotFoundError,
    OrganInvitationsDisabledError,
)
from .logs import DontLogFileException, DontHavePermissionException, DontExistCategoryException
from .game import GameAccountNotFoundError, GameSessionNotFoundError, GameSessionConflictError, GameVersionConflictError
from .newspaper import ExistNewsPaperError, ReaderError, AlreadyReaderError, NewsPaperPermissioError, NewsPaperHasOtherReadersError
from .setting import ParametrValidateError, ParametrExistError, RankValidateError, ChoisesValidateError
from .llm import LLMDailyLimitException, LLMConfigurationException, LLMRequestException, LLMResponseException

exceptions: list[type[BaseException]] = [
    GameAccountNotFoundError,
    GameSessionNotFoundError,
    GameSessionConflictError,
    GameVersionConflictError,
    LLMDailyLimitException,
    LLMConfigurationException,
    LLMRequestException,
    LLMResponseException,
    AccountLinkPlatformMissingError,
    AccountLinkRecipientNotFoundError,
    AccountLinkRateLimitExceededError,
    AccountLinkAlreadyPendingError,
    AccountLinkAlreadyLinkedError,
    AccountLinkAccountBannedError,
    AccountLinkAchievementDataError,
    AccountLinkCodesBlockedError,
    AccountLinkNotFoundError,
    AccountLinkClosedError,
    AccountLinkExpiredError,
    AccountLinkBusyError,
    AccountLinkUnexpectedCodeError,
    AccountLinkNotReadyError,
    AccountLinkRecipientChangedError,
    AccountLinkCodeRequiredError,
    AccountLinkConfirmationRequiredError,
    AccountLinkInvalidCodeError,
    AccountLinkDiscordOwnerChangedError,
    AccountLinkInitiatorNotFoundError,
    AccountLinkAccountNotFoundError,
    AccountLinkAccountsChangedError,
    AccountLinkRecipientRequiredError,
    AccountLinkWrongPlatformError,
    PromoCodeDontFindException,
    PromoCodeAlreadyExistsException,
    PromoCodeFundingException,
    PromoCodeTotalLimitException,
    PromoCodeUserLimitException,
    PromoCodeCooldownException,
    PromoCodeSettingsException,
    SeqDontExistException,
    PermissionException,
    UserDontFind,
    DBError, 
    RedisError,
    PathDontEnterException,
    DontSearchException,
    UpseqNotComeException,
    DontBeyonderException,
    BaseException,
    ALreadyBeyonderException,
    PathDontEnterFilterException,
    DontMemberError, 
    InOneOrganError, 
    ALreadyMemberError, 
    OrganPermissioError, 
    OrganPermissionNewRankError, 
    OrganPermissionPurposeRankError,
    ExistOrganError, 
    ClosenOrganError, 
    HiddenOrganError,
    ExistRankError, 
    ALreadyOwnerError, 
    DontEnterPurposeError,
    OrganHasOtherMembersError,
    OrganInvitationAlreadyExistsError,
    OrganInvitationNotFoundError,
    OrganInvitationsDisabledError,
    RankValidateError,
    ParametrExistError,
    ChoisesValidateError,
    ParametrValidateError,
    SeqBusyException,
    DontLogFileException, 
    DontHavePermissionException, 
    DontExistCategoryException,
    ExistNewsPaperError,
    ReaderError,
    AlreadyReaderError,
    NewsPaperPermissioError,
    NewsPaperHasOtherReadersError,
    QuestionDontFindException,
    AnswerDontFindException,
    QuestionAlreadyAnsweredException,
    QuestionDailyLimitException,
    ItemDontFindException,
    ItemQuantityException,
    ItemSelfTransferException,
    ItemUseUnavailableException,
    ItemTransferUnavailableException,
    MethodActionFullStudyError,
    HaveActivityPointsError,
    UpseqError
]

def get_exception_codes(codes: list[int] | None = None, types: list[str] | None = None):
    selected = [e for e in exceptions if (not codes or e.status_code in codes) and (not types or e.type() in types)]
    if codes or types:
        selected.insert(0, PermissionException)
    responses = {}
    for error in selected:
        response = responses.setdefault(error.status_code, {'description': '', 'model': error.model_response})
        descriptions = response['description'].split(' / ') if response['description'] else []
        if error.default_message not in descriptions:
            descriptions.append(error.default_message)
        response['description'] = ' / '.join(descriptions)
    return responses
