import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))

def run(d):
    from actions import handle
    return handle(d)

if __name__ == '__main__':
    try:
        print(json.dumps({'value':run(json.load(sys.stdin))},allow_nan=False))
    except Exception as error:
        print(json.dumps({'error':str(error) or 'Ошибка обработки данных'}))
