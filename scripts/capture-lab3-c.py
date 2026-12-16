#!/usr/bin/env python3
"""Capture timestamped team workload and Prometheus evidence; excludes Secrets."""
import argparse
import datetime as dt
import json
from pathlib import Path
import subprocess
import urllib.parse
import urllib.request

parser = argparse.ArgumentParser()
parser.add_argument('--label', required=True)
parser.add_argument('--context', default='kind-venue-lab2')
parser.add_argument('--namespace', default='venue-booking')
parser.add_argument('--prometheus', default='http://127.0.0.1:9090')
parser.add_argument('--output-dir', type=Path, default=Path('docs/lab3/evidence/c-team'))
args = parser.parse_args()
if not args.label.replace('-', '').replace('_', '').isalnum():
    parser.error('label must contain letters, digits, hyphens or underscores')
output = args.output_dir / (args.label + '.json')
if output.exists():
    parser.error(f'evidence file already exists: {output}')
ns = json.dumps(args.namespace)
selector = '{namespace=' + ns + '}'
queries = {
    'api_up': 'up{namespace=' + ns + ',service="api",endpoint="http"}',
    'deploy_desired': 'kube_deployment_spec_replicas' + selector,
    'deploy_available': 'kube_deployment_status_replicas_available' + selector,
    'sts_desired': 'kube_statefulset_replicas' + selector,
    'sts_ready': 'kube_statefulset_status_replicas_ready' + selector,
    'job_active': 'kube_job_status_active' + selector,
    'job_succeeded': 'kube_job_status_succeeded' + selector,
    'job_failed': 'kube_job_status_failed' + selector,
    'job_owner': 'kube_job_owner' + selector,
    'cron_last_schedule': 'kube_cronjob_status_last_schedule_time' + selector,
    'ds_desired': 'kube_daemonset_status_desired_number_scheduled' + selector,
    'ds_ready': 'kube_daemonset_status_number_ready' + selector,
    'restarts': 'sum by (pod)(kube_pod_container_status_restarts_total' + selector + ')',
    'cpu': 'sum by(pod)(rate(container_cpu_usage_seconds_total{namespace=' + ns + ',container!="",container!="POD"}[5m]))',
    'memory': 'sum by(pod)(container_memory_working_set_bytes{namespace=' + ns + ',container!="",container!="POD"})',
    'http_count': 'http_server_requests_seconds_count{namespace=' + ns + ',service="api",uri=~"/api/.*"}',
    'http_buckets': 'count by(pod)(http_server_requests_seconds_bucket{namespace=' + ns + ',service="api",uri=~"/api/.*"})',
}
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
evidence = {'captured_at': now.isoformat(), 'context': args.context, 'namespace': args.namespace, 'queries': {}}
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
for name, query in queries.items():
    url = args.prometheus + '/api/v1/query?' + urllib.parse.urlencode({'query': query, 'time': now.timestamp()})
    with opener.open(url, timeout=30) as response:
        result = json.load(response)
    if result.get('status') != 'success':
        raise RuntimeError(result)
    evidence['queries'][name] = {'promql': query, 'response': result}
with opener.open(args.prometheus + '/api/v1/targets', timeout=30) as response:
    evidence['targets'] = json.load(response)
for name, command in {
    'workloads': ['-n', args.namespace, 'get', 'deploy,sts,ds,cronjob,job,pod,pvc', '-o', 'json'],
    'nodes': ['get', 'nodes', '-o', 'json'],
    'monitoring': ['-n', 'monitoring', 'get', 'pods,pvc', '-o', 'json'],
}.items():
    evidence[name] = json.loads(subprocess.check_output(['kubectl', '--context', args.context] + command, text=True))
output.parent.mkdir(parents=True, exist_ok=True)
with output.open('x', encoding='utf-8') as evidence_file:
    evidence_file.write(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n')
print(str(output), now.isoformat())
for name, value in evidence['queries'].items():
    print(name, [(row['metric'], row['value'][1]) for row in value['response']['data']['result']])
