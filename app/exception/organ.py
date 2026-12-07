from app.exception.base import BaseException

class OrganException(BaseException):
    default_message = 'The organ exception'

class DontMemberError(OrganException):
    default_message = 'Пользователь не участник организации'
    status_code = 458

class ALreadyMemberError(OrganException):
    default_message = 'Пользователь уже участник организации'
    status_code = 459

class OrganPermissioError(BaseException):
    default_message = 'Нет доступа'    
    status_code = 460

class OrganPermissionNewRankError(BaseException):
    default_message = 'Нет доступа, новый ранг выше или равен вашему'    
    status_code = 461

class OrganPermissionPurposeRankError(BaseException):
    default_message = 'Нет доступа, ранг участника выше или равен вашему'    
    status_code = 462

class InOneOrganError(OrganException):
    default_message = 'Пользователь не участник вашей организации'
    status_code = 463

class ExistOrganError(OrganException):
    default_message = 'Организация не найдена'
    status_code = 464

class HiddenOrganError(OrganException):
    default_message = 'Информация о организации скрыта'
    status_code = 465

class ClosenOrganError(OrganException):
    default_message = 'Прямое вступление в организацию закрыто'
    status_code = 466
    
class ExistRankError(OrganException):
    default_message = 'Такого ранга нету'
    status_code = 467

class ALreadyOwnerError(OrganException):
    default_message = 'Вы уже глава организации'
    status_code = 468
    
class DontEnterPurposeError(OrganException):
    default_message = 'Вы не указали участника'
    status_code = 469

class OrganHasOtherMembersError(OrganException):
    default_message = 'Удалить организацию можно, только если владелец — единственный участник'
    status_code = 476


class OrganEventNotFoundError(OrganException):
    default_message = 'Запись летописи не найдена'
    status_code = 404


class OrganChronicleAlreadyRestoredError(OrganException):
    default_message = 'Летопись организации уже восстановлена'
    status_code = 409


class OrganInvitationNotFoundError(OrganException):
    default_message = 'Приглашение не найдено или больше не действует'
    status_code = 404


class OrganInvitationsDisabledError(OrganException):
    default_message = 'Приглашения в эту организацию отключены'
    status_code = 478


class OrganInvitationAlreadyExistsError(OrganException):
    default_message = 'У пользователя уже есть действующее приглашение в эту организацию'
    status_code = 479


class OrganApplicationNotFoundError(OrganException):
    default_message = 'Заявка на вступление не найдена или больше не действует'
    status_code = 404


class OrganApplicationsDisabledError(OrganException):
    default_message = 'Заявки на вступление в эту организацию отключены'
    status_code = 403


class OrganOpenForEntryError(OrganException):
    default_message = 'Вход в организацию открыт. Вы можете вступить напрямую.'
    status_code = 400


class OrganApplicationAlreadyExistsError(OrganException):
    default_message = 'У пользователя уже есть действующая заявка в эту организацию'
    status_code = 409


class WarehouseNotFoundError(BaseException):
    status_code = 404
    default_message = 'Склад не найден'


class WarehouseNotEmptyError(BaseException):
    status_code = 409
    default_message = 'Удалить можно только пустой склад'


class OrganWarehousesNotEmptyError(WarehouseNotEmptyError):
    default_message = 'Перед удалением организации освободите её склады'
