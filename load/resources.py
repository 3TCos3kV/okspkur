import argparse
import csv
import datetime
import json
import re
import signal
import subprocess
import time
from pathlib import Path

COLUMNS = ['at_utc', 'epoch_s', 'phase', 'app_cpu_pct', 'db_cpu_pct', 'app_mem_mib', 'db_mem_mib',
           'connections', 'active', 'waiting', 'wait_events']
ACTIVITY = """
SELECT json_build_object(
 'connections', count(*),
 'active', count(*) FILTER (WHERE state='active'),
 'waiting', count(*) FILTER (WHERE state='active' AND wait_event IS NOT NULL),
 'wait_events', coalesce(string_agg(DISTINCT wait_event_type || ':' || wait_event, ',')
    FILTER (WHERE state='active' AND wait_event IS NOT NULL), '')
)
FROM pg_stat_activity
WHERE datname=current_database() AND backend_type='client backend' AND pid<>pg_backend_pid();
"""

def memory_mib(text):
    number, unit = re.match(r'([0-9.]+)\s*([A-Za-z]+)', text.strip()).groups()
    factors = {'B': 1/1048576, 'kB': 1000/1048576, 'KB': 1000/1048576, 'KiB': 1/1024,
               'MB': 1000000/1048576, 'MiB': 1, 'GB': 1000000000/1048576, 'GiB': 1024}
    return float(number) * factors[unit]


def command(args):
    return subprocess.check_output(args, text=True, timeout=20).strip()


def container_ids():
    ids = {name: command(['docker', 'compose', 'ps', '-q', name]) for name in ['app', 'db']}
    if not all(ids.values()):
        raise SystemExit('Сначала поднимите app и db')
    return ids


def cpu_memory(ids):
    rows = command(['docker', 'stats', '--no-stream', '--format', '{{json .}}', *ids.values()])
    result = {}
    for line in rows.splitlines():
        item = json.loads(line)
        for name, full_id in ids.items():
            identifier = item.get('ID') or item.get('Container')
            if identifier and full_id.startswith(identifier):
                result[name + '_cpu_pct'] = float(item['CPUPerc'].rstrip('%'))
                result[name + '_mem_mib'] = memory_mib(item['MemUsage'].split('/')[0])
    if len(result) != 4:
        raise RuntimeError('Не удалось разобрать docker stats: ' + rows)
    return result


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='action', required=True)
    idle = sub.add_parser('idle')
    idle.add_argument('--cpu-limit', type=float, default=20)
    idle.add_argument('--stable', type=int, default=3)
    idle.add_argument('--timeout', type=int, default=180)
    record = sub.add_parser('record')
    record.add_argument('--output', required=True)
    record.add_argument('--phase-file', required=True)
    record.add_argument('--interval', type=float, default=2)
    args = parser.parse_args()
    ids = container_ids()
    if args.action == 'idle':
        deadline = time.monotonic() + args.timeout
        stable = 0
        while time.monotonic() < deadline:
            row = cpu_memory(ids)
            print('CPU app={app_cpu_pct:.2f} %, db={db_cpu_pct:.2f} %'.format(**row), flush=True)
            stable = stable + 1 if max(row['app_cpu_pct'], row['db_cpu_pct']) < args.cpu_limit else 0
            if stable >= args.stable:
                return
            time.sleep(2)
        raise SystemExit('CPU не вернулся к простою. Проверьте постороннюю нагрузку и повторите ступень.')
    running = True
    def stop(_signum, _frame):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, 'w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        while running:
            started = time.monotonic()
            row = cpu_memory(ids)
            activity = json.loads(command(['docker', 'compose', 'exec', '-T', 'db', 'psql', '-XqAt',
                '-U', 'ivan_tikhonov', '-d', 'ivan_tikhonov', '-c', ACTIVITY]))
            now = datetime.datetime.now(datetime.timezone.utc)
            row.update(activity)
            row.update(at_utc=now.isoformat(), epoch_s=now.timestamp(),
                       phase=Path(args.phase_file).read_text().strip())
            writer.writerow(row)
            file.flush()
            time.sleep(max(0, args.interval - (time.monotonic() - started)))

if __name__ == '__main__':
    main()
