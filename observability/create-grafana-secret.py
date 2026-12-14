#!/usr/bin/env python3
"""Create a random local Grafana credential only if the Secret does not exist."""
import base64
import json
import os
import secrets
import subprocess

cmd = ['kubectl', '--context', os.environ.get('LAB3_KUBE_CONTEXT', 'kind-venue-lab2'), '-n', 'monitoring']
found = subprocess.run(cmd + ['get', 'secret', 'lab3-grafana-admin', '--ignore-not-found', '-o', 'name'], check=True, capture_output=True, text=True)
if found.stdout.strip():
    print('Existing Grafana credential retained')
else:
    data = {'admin-user': 'admin', 'admin-password': secrets.token_urlsafe(32)}
    manifest = {'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': 'lab3-grafana-admin', 'namespace': 'monitoring'}, 'type': 'Opaque', 'data': {k: base64.b64encode(v.encode()).decode() for k, v in data.items()}}
    subprocess.run(cmd + ['create', '-f', '-'], input=json.dumps(manifest), text=True, check=True)
