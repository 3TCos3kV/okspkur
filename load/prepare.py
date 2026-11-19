import argparse
import json
import subprocess
import urllib.request
from pathlib import Path

SQL = """
SET search_path TO ivan_tikhonov;
SELECT json_build_object(
 'slot_ids', (SELECT json_agg(id ORDER BY id) FROM (
   SELECT s.id FROM slots s JOIN specialists sp ON sp.id=s.specialist_id
   JOIN services sv ON sv.id=1 AND sv.specialty=sp.specialty
   WHERE s.ends_at-s.starts_at >= make_interval(mins => sv.duration_min)
     AND s.starts_at >= timestamptz '2026-11-01 00:00:00+03'
     AND s.starts_at < timestamptz '2027-03-01 00:00:00+03'
     AND NOT EXISTS (SELECT 1 FROM bookings b WHERE b.slot_id=s.id AND b.status='active')
 ) q),
 'booking_ids', (SELECT json_agg(id ORDER BY id) FROM bookings WHERE status='active'),
 'bookings', (SELECT count(*) FROM bookings),
 'slots', (SELECT count(*) FROM slots)
);
"""

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://localhost:8080')
    parser.add_argument('--output', default='load/results/fixtures.json')
    args = parser.parse_args()
    command = ['docker', 'compose', 'exec', '-T', 'db', 'psql', '-X', '-qAt', '-v', 'ON_ERROR_STOP=1',
               '-U', 'ivan_tikhonov', '-d', 'ivan_tikhonov', '-c', SQL]
    data = json.loads(subprocess.check_output(command, text=True))
    if data['bookings'] != 80000 or data['slots'] != 200000:
        raise SystemExit('Сначала выполните seed working. Ожидаются 80 000 записей и 200 000 слотов.')
    if not data['slot_ids'] or not data['booking_ids']:
        raise SystemExit('Нет идентификаторов для записывающих операций')
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data), encoding='utf-8')
    request = urllib.request.Request(args.base + '/api/auth/login', data=b'{"login":"admin","password":"demo"}',
                                     headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=30) as response:
        token = json.load(response)['token']
    urls = [
        '/api/bookings?page=1&size=20',
        '/api/bookings?status=active&specialistId=1&from=2026-10-01&to=2026-10-31&page=1&size=20',
        '/api/bookings/100', '/api/services',
        '/api/services/1/free-slots?from=2026-10-12&to=2026-10-18&page=1&size=20',
        '/api/summary?from=2026-09-01&to=2026-09-30',
    ]
    for _ in range(3):
        for path in urls:
            request = urllib.request.Request(args.base + path, headers={'Authorization': 'Bearer ' + token})
            with urllib.request.urlopen(request, timeout=30) as response:
                response.read()
    print(f'Рабочее наполнение: {data["bookings"]} записей, {data["slots"]} слотов')
    print(f'Подготовлено: свободных слотов {len(data["slot_ids"])}, активных записей {len(data["booking_ids"])}')
    print('Прогрев чтения: 3 запроса на каждую операцию; эти запросы в метрики ступени не входят')

if __name__ == '__main__':
    main()
