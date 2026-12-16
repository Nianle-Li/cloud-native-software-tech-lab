#!/usr/bin/env python3
"""Observe one real automatic CronJob run and restore its original schedule."""
import argparse
import json
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path


KUBECTL = ['kubectl', '--context', 'kind-venue-lab2', '-n', 'venue-booking']
CRONJOB = 'venue-report-daily'
TEMPORARY_SCHEDULE = '* * * * *'
BEIJING = timezone(timedelta(hours=8))


def run(*args):
    return subprocess.check_output(KUBECTL + list(args), text=True)


def now():
    return datetime.now(BEIJING).isoformat()


def jobs():
    return json.loads(run('get', 'jobs', '-o', 'json'))['items']


def set_schedule(schedule):
    patch = json.dumps({'spec': {'schedule': schedule}})
    run('patch', 'cronjob', CRONJOB, '--type=merge', '-p', patch)


def write_json(output, value):
    output.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def observe(output_dir):
    original = json.loads(run('get', 'cronjob', CRONJOB, '-o', 'json'))
    write_json(output_dir / 'cron-before.json', original)
    uid = original['metadata']['uid']
    existing = {job['metadata']['name'] for job in jobs()}
    trace = {
        'started_at': now(),
        'original_schedule': original['spec']['schedule'],
        'temporary_schedule': TEMPORARY_SCHEDULE,
        'observations': [],
    }
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    query = urllib.parse.urlencode({'query': 'kube_job_status_active{namespace="venue-booking"}'})
    query_url = 'http://127.0.0.1:9090/api/v1/query?' + query

    try:
        set_schedule(TEMPORARY_SCHEDULE)
        trace['schedule_changed_at'] = now()
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            candidates = [
                job for job in jobs()
                if job['metadata']['name'] not in existing
                and any(owner['uid'] == uid and owner.get('kind') == 'CronJob'
                        for owner in job['metadata'].get('ownerReferences', []))
            ]
            row = {
                'at': now(),
                'jobs': [{'name': job['metadata']['name'], 'status': job.get('status', {})}
                         for job in candidates],
            }
            with opener.open(query_url, timeout=20) as response:
                row['prometheus_active'] = json.load(response)
            trace['observations'].append(row)
            if candidates:
                target = candidates[0]
                job_name = target['metadata']['name']
                trace['scheduled_job'] = job_name
                if target.get('status', {}).get('succeeded', 0) > 0:
                    trace['completed_at'] = now()
                    write_json(output_dir / 'cron-job.json', target)
                    logs = run('logs', 'job/' + job_name)
                    (output_dir / 'cron-job.txt').write_text(logs, encoding='utf-8')
                    print('Automatically scheduled and completed:', job_name, flush=True)
                    return
            time.sleep(5)
        raise RuntimeError('No automatically scheduled successful Job within 240 seconds')
    finally:
        set_schedule(trace['original_schedule'])
        restored = json.loads(run('get', 'cronjob', CRONJOB, '-o', 'json'))
        write_json(output_dir / 'cron-restored.json', restored)
        trace['restored_at'] = now()
        trace['restored_schedule'] = restored['spec']['schedule']
        write_json(output_dir / 'cron-timeline.json', trace)
        print('Restored schedule:', trace['restored_schedule'], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True, type=Path,
                        help='new directory for this run; an existing path is rejected')
    args = parser.parse_args()
    try:
        args.output_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f'evidence directory already exists: {args.output_dir}')
    observe(args.output_dir)


if __name__ == '__main__':
    main()
