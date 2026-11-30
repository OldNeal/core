from app.logging.base import botlog


def log_sample_read(sample_id: int) -> None:
    botlog.logger.bind(sample_id=sample_id).info('Запись прочитана')
