"""Атомарная синхронизация полного app-ads.txt с публичной developer page CAS."""
from pathlib import Path
import argparse
import os
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://vb598e763.cas-apps.com/app-ads.txt'
MIN_LINES = 1000
MAX_BYTES = 10 * 1024 * 1024


def parse(text):
    """Проверяет активные строки и возвращает их без комментариев."""
    result = []
    for raw in text.splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        if '=' in line and ',' not in line:
            key, value = line.split('=', 1)
            if not key.strip().isalpha() or not value.strip():
                raise ValueError(f'Некорректная директива: {line}')
        else:
            fields = [part.strip() for part in line.split(',')]
            if len(fields) not in (3, 4) or not all(fields) or fields[2] not in ('DIRECT', 'RESELLER') or '.' not in fields[0]:
                raise ValueError(f'Некорректная запись: {line}')
        result.append(line)
    if not result:
        raise ValueError('Пустой список')
    return result


def validate(source, previous=''):
    """Отклоняет HTML, обрезанные ответы и файлы без записи CAS."""
    records = parse(source)
    if len(records) < MIN_LINES:
        raise ValueError(f'Слишком мало строк: {len(records)}; ожидалось не менее {MIN_LINES}')
    if not any(line.split(',', 1)[0].strip().lower() == 'cas.ai' and ', DIRECT' in line.upper() for line in records):
        raise ValueError('В ответе отсутствует DIRECT-запись cas.ai')
    if previous.strip():
        previous_count = len(parse(previous))
        if previous_count >= MIN_LINES and len(records) < previous_count // 2:
            raise ValueError(f'Подозрительное сокращение файла: было {previous_count}, стало {len(records)}')
    return records


def sync(output, fetch):
    """Заменяет файл только после успешной загрузки и полной проверки."""
    previous_bytes = output.read_bytes() if output.exists() else b''
    previous = previous_bytes.decode('utf-8-sig') if previous_bytes else ''
    source = fetch()  # Любые ошибки происходят до записи файла.
    records = validate(source, previous)
    result = source.encode('utf-8')
    if result == previous_bytes:
        print(f'Изменений нет; проверено активных строк: {len(records)}')
        return False
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', dir=output.parent, delete=False) as temp:
            name = temp.name
            temp.write(result)
        os.chmod(name, 0o644)
        os.replace(name, output)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)
    print(f'Файл обновлён из официального источника CAS; активных строк: {len(records)}')
    return True


def download():
    request = Request(URL, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'Accept': 'text/plain, */*;q=0.8',
    })
    with urlopen(request, timeout=60) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f'Ответ CAS превышает {MAX_BYTES} байт')
    return data.decode('utf-8-sig')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Локальный полный файл CAS для проверки без сети')
    args = parser.parse_args()
    sync(ROOT / 'app-ads.txt',
         (lambda: args.source.read_text(encoding='utf-8-sig')) if args.source else download)
