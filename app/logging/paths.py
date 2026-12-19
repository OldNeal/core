from pathlib import PurePath

class LogPaths:
    logs = PurePath('logs/')
    base = logs / PurePath('base/')
    beyonder = logs / PurePath('beyonder/')
    organ = logs / PurePath('organ/')
    newspaper = logs / PurePath('newspaper/')
    user = logs / PurePath('user/')
    chat = logs / PurePath('chat/')
    question = logs / PurePath('question/')
    promocode = logs / PurePath('promocode/')
    activtiy = logs / PurePath('activtiy/')
    item = logs / PurePath('item/')
    achievement = logs / PurePath('achievement/')
    llm = logs / PurePath('llm/')

    categories = {
        'logs': logs,
        'base':base,
        'beyonder':beyonder,
        'organ':organ,
        'newspaper':newspaper,
        'user':user,
        'chat': chat,
        'question':question,
        'promocode':promocode,
        'activtiy':activtiy,
        'item': item,
        'achievement': achievement,
        'llm': llm,
    }

    @classmethod
    def get(cls, category: str):
        path = cls.categories.get(category)
        return path

