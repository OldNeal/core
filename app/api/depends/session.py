from app.db.base import async_session_maker
from app.logging.base import botlog


async def run_transaction_callbacks(session, event: str):
    for callback in session.info.pop(event, ()):
        try:
            await callback()
        except Exception:
            botlog.logger.exception('Ошибка при завершении транзакции', event_name=event)

def get_session(commit: bool = True):
    async def wrapper():
        async with async_session_maker() as session:
            try:
                yield session
                if commit:
                    await session.commit()
            except BaseException:
                session.info.pop('after_commit', None)
                await run_transaction_callbacks(session, 'after_rollback')
                await session.rollback()
                raise
            else:
                if commit:
                    session.info.pop('after_rollback', None)
                    await run_transaction_callbacks(session, 'after_commit')
            finally:
                await session.close()
    return wrapper
