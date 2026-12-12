import asyncio, json, uuid, sys, os
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from dict_nealbot import ga_path, seq_time, groups
from app.db.dao.models import DAO, Base
from app.db.decor import connection
from app.logic.activity import ActivityLogic

@connection()
async def export_data(session):
    dao = DAO(session)
    with open('organ.json', encoding='UTF-8') as f:
        datas = json.loads(f.read())
        for tg_id, data in datas.items():
            print(tg_id)
            organ = await dao.organ.find_one_or_none({'name':data.get('name')})
            if organ:
                organ.name = data.get('name')
                organ.description = data.get('description')
                organ.created_at = datetime.fromisoformat(data.get('created'))
            else:
                organ = await dao.organ.add({'name':data.get('name'), 'description':data.get('description'), 'created_at':datetime.fromisoformat(data.get('created'))})

    with open('user.json', encoding='UTF-8') as f:
        datas = json.loads(f.read())
        for tg_id, data in datas.items():
            print(tg_id)
            tg_id = int(tg_id)
            user = await dao.user.query_by_tg_id(tg_id)
            if user:
                user.tg_user.fullname = data.get('name')
                user.tg_user.username = data.get('username')
                user.tg_user.tg_id = tg_id
            else:
                tguser = await dao.tguser.add({'fullname':data.get('name'), 'username':data.get('username'), 'tg_id':tg_id})
                user = await dao.user.add({'tg_id':tg_id})
            if data.get('organ'):
                member = await dao.member.query_by_user_id(user.id)
                organ = await dao.organ.find_one_or_none({'name':data.get('organ')})
                if organ:
                    if member:
                        member.organ_id = organ.id
                        member.rank = data.get('rank')
                        member.titul = data.get('titul')
                    else:
                        member = await dao.member.add({'user_id':user.id, 'organ_id':organ.id, 'rank':data.get('rank'), 'titul':data.get('titul')})

    with open('beyonder.json', encoding='UTF-8') as f:
        datas = json.loads(f.read())
        for tg_id, data in datas.items():
            print(tg_id)
            old_update = datetime.fromisoformat(data.get('update'))
            new_update = old_update + timedelta(days=seq_time.get(data.get('seq')-1, 0))
            created = datetime.fromisoformat(data.get('created'))
            user = await dao.user.query_by_tg_id(int(tg_id))
            if user:
                beyonder = await dao.beyonder.query_by_user_id(user.id)
                path = await dao.path.query_by_name(data.get('path'))
                if data.get('seq') > 0:
                    sequence = path.sequences.get(data.get('seq'))
                    new_data = {'user_id':user.id, 'seq_id':sequence.id, 'next_upseq':new_update, 'last_upseq':old_update, 'created_at':created}
                    if beyonder:
                        await dao.beyonder.update_one(beyonder, new_data)
                    else:
                        beyonder = await dao.beyonder.add(new_data)
                else:
                    sequence = path.sequences.get(0)
                    greatancient = await dao.greatancient.find_one_or_none({'id':path.ga_id})
                    new_data = {'user_id':user.id, 'seq_id':sequence.id, 'ga_id':greatancient.id, 'next_upseq':new_update, 'last_upseq':old_update, 'created_at':created}
                    if beyonder:
                        await dao.beyonder.update_one(beyonder, new_data)
                    else:
                        beyonder = await dao.beyonder.add(new_data)          
            else:
                print(tg_id)

@connection()
async def export_path_sistem(session):
    dao = DAO(session)  
    for ga, paths in ga_path.items():
        for path_data in paths[1:]:
            ga_name = path_data.pop(-1)
            group = [gr for gr, ga in groups.items() if ga_name.lower() in ga][0]
            ga = await dao.greatancient.find_one_or_none({'name':ga_name})
            if ga == None:
               ga = await dao.greatancient.add({'name':ga_name, 'group':group})
            else:
               ga.group = group
            path = await dao.path.query_by_name(path_data[0])
            if path == None:
                path = await dao.path.add({'ga_id':ga.id})
                seqs = await dao.sequence.add_many([{'number':s, 'name':p, 'path_id':path.id} for s, p in path_data.items()])

@connection()
async def import_path_db(session):
    dao = DAO(session)  
    paths = await dao.path.find_all()
    with open('paths.json', 'w+', encoding='UTF-8') as f:
        f.write(json.dumps([{"id":p.id, "custom_emodzi_id":p.custom_emodzi_id} for p in paths]))
    gas = await dao.greatancient.find_all()
    with open('gas.json', 'w+', encoding='UTF-8') as f:
        f.write(json.dumps([{"id":p.id, "custom_emodzi_id":p.custom_emodzi_id} for p in gas]))

@connection()
async def export_path_db(session):
    dao = DAO(session)  

    with open('paths.json', encoding='UTF-8') as f:
        datas = json.loads(f.read())
        for data in datas:
            new = await dao.path.update_one_by_id(data.get('id'), data)
            print(new.id, new.custom_emodzi_id)
            await dao.commit()

    with open('gas.json', encoding='UTF-8') as f:
        datas = json.loads(f.read())
        for data in datas:
            new = await dao.greatancient.update_one_by_id(data.get('id'), data)
            print(new.id, new.custom_emodzi_id)
            await dao.commit()

@connection(commit=True)
async def test(session):
    dao = DAO(session)
    
def count_lines(directory = './app'):    
    total_lines = 0
    for root, dirs, files in os.walk(directory):
        if 'venv' in root: continue 
        for file in files:
            if file.endswith('.py'):
                with open(os.path.join(root, file), 'r', encoding='utf-8') as f:
                    total_lines += len(f.readlines())
    return total_lines

print(uuid.uuid4())