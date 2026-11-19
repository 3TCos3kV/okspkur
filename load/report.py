import argparse
import csv
import json
from pathlib import Path


def stages(directory, group):
    found = []
    for path in Path(directory).glob('*.json'):
        data = json.loads(path.read_text())
        if data.get('meta', {}).get('group') == group and 'result' in data:
            found.append((path, data))
    return sorted(found, key=lambda pair: (pair[1]['meta']['rate'], pair[1]['meta']['at_utc']))


def load_report(args):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    records = stages(args.directory, args.group)
    if not records:
        raise SystemExit('Нет сводок выбранной серии')
    directory = Path(args.directory)
    columns = ['file', 'rate', 'p50_ms', 'p95_ms', 'max_ms', 'error_pct', 'http_error_pct', 'contract_error_pct',
               'dropped_iterations', 'actual_rps_window', 'drain_s', 'expected_409', 'passed', 'pool_size']
    with (directory / (args.group + '-table.csv')).open('w', newline='', encoding='utf-8-sig') as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for path, data in records:
            writer.writerow(dict(file=path.name, rate=data['meta']['rate'], pool_size=data['meta'].get('pool_size', 10),
                                 **{key: data['result'].get(key) for key in columns if key not in ['file', 'rate', 'pool_size']}))
    rates = [data['meta']['rate'] for _, data in records]
    p95 = [data['result']['p95_ms'] for _, data in records]
    actual = [data['result']['actual_rps_window'] for _, data in records]
    for kind, values, ylabel in [('p95', p95, 'p95, мс'), ('throughput', actual, 'Завершено в окне, запросов/с')]:
        fig, ax = plt.subplots(figsize=(9, 4.8), layout='constrained')
        ax.plot(rates, values, 'o-', label=args.group)
        if kind == 'p95':
            ax.axhline(500, color='firebrick', linestyle='--', label='Порог 500 мс')
        else:
            ax.plot(rates, rates, '--', color='gray', label='Заданный поток')
        ax.set(xlabel='Заданная частота, запросов/с', ylabel=ylabel)
        ax.set_ylim(bottom=0)
        ax.grid(alpha=.25)
        ax.legend()
        fig.savefig(directory / f'{args.group}-{kind}.png', dpi=180)
        plt.close(fig)
    for path, data in records:
        r = data['result']
        print(path.name, 'RATE', data['meta']['rate'], 'p95', r['p95_ms'], 'ошибки %', r['error_pct'],
              'пропуски', r['dropped_iterations'], 'факт', round(r['actual_rps_window'], 3), 'порог', r['passed'])
    print('Созданы таблица CSV и графики p95 и фактической частоты.')


def resource_report(args):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    path = Path(args.resources)
    with path.open() as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise SystemExit('Пустой ряд ресурсов')
    time = [float(r['epoch_s']) - float(rows[0]['epoch_s']) for r in rows]
    marks = [i for i in range(1, len(rows)) if rows[i]['phase'] != rows[i-1]['phase']]
    charts = [
        ('cpu', ['app_cpu_pct', 'db_cpu_pct'], ['Приложение', 'PostgreSQL'], 'CPU, % одного ядра'),
        ('memory', ['app_mem_mib', 'db_mem_mib'], ['Приложение', 'PostgreSQL'], 'Занятая память, МиБ'),
        ('connections', ['connections', 'active', 'waiting'], ['Все клиентские', 'Active', 'Active с ожиданием'], 'Соединения'),
    ]
    for name, keys, labels, ylabel in charts:
        fig, ax = plt.subplots(figsize=(10, 4.6), layout='constrained')
        for key, label in zip(keys, labels):
            ax.plot(time, [float(r[key]) for r in rows], marker='.', label=label)
        for i in marks:
            ax.axvline(time[i], color='gray', linestyle='--', alpha=.7)
            ax.text(time[i], 1, rows[i]['phase'], transform=ax.get_xaxis_transform(), ha='left', va='bottom')
        ax.set(xlabel='Секунды от начала наблюдения', ylabel=ylabel)
        ax.set_ylim(bottom=0)
        ax.grid(alpha=.25)
        ax.legend()
        fig.savefig(path.with_name(path.stem + '-' + name + '.png'), dpi=180)
        plt.close(fig)
    print('Созданы три графика рядом с', path)
    for phase in ['idle', 'load', 'cooldown']:
        part = [row for row in rows if row['phase'] == phase]
        if part:
            print(phase, 'отсчётов', len(part), 'CPU app max', max(float(r['app_cpu_pct']) for r in part),
                  'CPU db max', max(float(r['db_cpu_pct']) for r in part),
                  'соединений max', max(int(r['connections']) for r in part),
                  'active max', max(int(r['active']) for r in part))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', default='load/results')
    parser.add_argument('--group', default='mixed')
    parser.add_argument('--resources')
    args = parser.parse_args()
    resource_report(args) if args.resources else load_report(args)

if __name__ == '__main__':
    main()
