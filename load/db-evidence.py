import argparse
import json
import subprocess
import time
import urllib.request
from pathlib import Path


def sql(text):
    return subprocess.check_output(['docker', 'compose', 'exec', '-T', 'db', 'psql', '-XqAt',
        '-v', 'ON_ERROR_STOP=1', '-U', 'ivan_tikhonov', '-d', 'ivan_tikhonov', '-c', text], text=True).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=['list', 'free', 'summary'])
    parser.add_argument('--size', type=int, choices=[20, 100], default=20)
    parser.add_argument('--base', default='http://localhost:8080')
    args = parser.parse_args()
    paths = {
        'list': f'/api/bookings?page=1&size={args.size}',
        'free': f'/api/services/1/free-slots?from=2026-10-12&to=2026-10-18&page=1&size={args.size}',
        'summary': '/api/summary?from=2026-09-01&to=2026-09-30',
    }
    login = urllib.request.Request(args.base + '/api/auth/login', data=b'{"login":"admin","password":"demo"}',
                                   headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(login, timeout=30) as response:
        token = json.load(response)['token']
    request = urllib.request.Request(args.base + paths[args.operation], headers={'Authorization': 'Bearer ' + token})
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()
    sql('SELECT public.pg_stat_statements_reset();')
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()
        client_ms = (time.perf_counter() - started) * 1000
        headers = {key: response.headers[key] for key in ['X-Response-Time-Ms', 'X-Db-Time-Ms', 'X-Db-Queries']}
    rows = json.loads(sql("""
    SELECT coalesce(json_agg(q), '[]'::json) FROM (
      SELECT calls, total_exec_time, mean_exec_time, rows, query
      FROM public.pg_stat_statements
      WHERE dbid=(SELECT oid FROM pg_database WHERE datname=current_database())
        AND query ~* '(bookings|slots|specialists|services|users)'
        AND query NOT ILIKE '%pg_stat_statements%'
      ORDER BY total_exec_time DESC
    ) q;
    """))
    result = {'operation': args.operation, 'size': args.size, 'path': paths[args.operation],
              'client_ms': client_ms, 'headers': headers, 'data_sql_calls': sum(r['calls'] for r in rows), 'queries': rows}
    output = Path(f'load/results/evidence-{args.operation}-{args.size}')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    text = [f'URL {paths[args.operation]}', f'Клиент {client_ms:.2f} мс', str(headers),
            f'SQL к данным: {result["data_sql_calls"]}']
    for row in rows:
        text.extend([f'calls={row["calls"]}; total={row["total_exec_time"]:.3f} мс; rows={row["rows"]}', row['query'], ''])
    text = '\n'.join(text)
    output.with_suffix('.txt').write_text(text, encoding='utf-8')
    print(text)

if __name__ == '__main__':
    main()
