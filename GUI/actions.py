import arena, json, platform
from pathlib import Path

def handle(d):
    if d['action']=='installed':
        if d['test']:
            raise ValueError('Сеть отключена в тесте')
        try:
            return arena.installed()
        except (OSError,ValueError,TypeError,AttributeError,arena.http.client.HTTPException):
            raise ValueError('Ollama недоступен. Проверьте локальный сервер на порту 11434.') from None
    if d['action']=='fit':
        ram=float(d['ram'] or arena.memory())
        if not 0<ram<=100000:
            raise ValueError('Укажите объём оперативной памяти')
        return dict(ram=ram,cpu=platform.machine(),choices=arena.fit(ram,int(d['context'])))
    if d['action']=='tasks':
        return json.loads(Path('tasks.json').read_text())
    try:
        tasks=json.loads(d['tasks'])
    except json.JSONDecodeError as e:
        raise ValueError(f'Некорректный JSON · строка {e.lineno}, столбец {e.colno}') from None
    if isinstance(tasks,list):
        for i,task in enumerate(tasks,1):
            if not isinstance(task,dict) or not all(isinstance(task.get(k),str) and task[k].strip() for k in ('prompt','answer')):
                raise ValueError(f'Задание {i} · нужны непустые строки prompt и answer')
    local=d['local']
    if not isinstance(tasks,list) or not tasks:
        raise ValueError('Добавьте задания в формате JSON')
    if local and d['test']:
        raise ValueError('Тест не обращается к Ollama')
    models=list(dict.fromkeys(d['models'].replace(',',' ').split())) if local else ['A','B']
    if not models or any('cloud' in m.lower() for m in models):
        raise ValueError('Укажите теги установленных локальных моделей')
    from time import perf_counter
    repeat=int(d.get('repeat',1))
    if repeat not in (1,3,5) or len(tasks)*repeat*len(models)>2000:
        raise ValueError('Выберите 1, 3 или 5 проходов, до 2000 ответов за запуск')
    attempts=[]
    def measured(model,prompt):
        start=perf_counter()
        answer=(arena.generate if local else arena.demo)(model,prompt)
        task=tasks[len(attempts)%len(tasks)]
        attempts.append(dict(model=model,ms=(perf_counter()-start)*1000,prompt=prompt,answer=answer,expected=task['answer'],
                             correct=answer.strip().casefold()==task['answer'].strip().casefold()))
        return answer
    try:
        if local: arena.validate_models(models)
        rows=arena.benchmark(models,tasks*repeat,measured)
    except (OSError,arena.http.client.HTTPException):
        raise ValueError('Нет ответа от локального Ollama. Проверьте запуск сервера и теги.')
    return dict(rows=rows,attempts=attempts)
