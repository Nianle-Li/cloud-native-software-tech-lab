#!/usr/bin/env python3
"""Observe one real automatic CronJob run and restore its original schedule."""
import subprocess,json,pathlib,datetime,time,urllib.request,urllib.parse
p=pathlib.Path('docs/lab3/evidence/c-team')
cmd=['kubectl','--context','kind-venue-lab2','-n','venue-booking']
def run(args): return subprocess.check_output(cmd+args,text=True)
def now(): return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat()
def jobs(): return json.loads(run(['get','jobs','-o','json']))['items']
original=json.loads(run(['get','cronjob','venue-report-daily','-o','json']))
(p/'cron-before.json').write_text(json.dumps(original,indent=2)+'\n')
uid=original['metadata']['uid']; existing={j['metadata']['name'] for j in jobs()}
trace={'started_at':now(),'original_schedule':original['spec']['schedule'],'temporary_schedule':'* * * * *','observations':[]}
op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
 run(['patch','cronjob','venue-report-daily','--type=merge','-p',json.dumps({'spec':{'schedule':'* * * * *'}})])
 trace['schedule_changed_at']=now()
 deadline=time.monotonic()+240
 target=None
 while time.monotonic()<deadline:
  candidates=[j for j in jobs() if j['metadata']['name'] not in existing and any(o['uid']==uid and o.get('kind')=='CronJob' for o in j['metadata'].get('ownerReferences',[]))]
  row={'at':now(),'jobs':[{'name':j['metadata']['name'],'status':j.get('status',{})} for j in candidates]}
  query='kube_job_status_active{namespace="venue-booking"}'
  row['prometheus_active']=json.load(op.open('http://127.0.0.1:9090/api/v1/query?'+urllib.parse.urlencode({'query':query}),timeout=20))
  trace['observations'].append(row)
  if candidates:
   target=candidates[0];trace['scheduled_job']=target['metadata']['name']
   if target.get('status',{}).get('succeeded',0)>0:
    trace['completed_at']=now()
    (p/'cron-job.json').write_text(json.dumps(target,indent=2)+'\n')
    (p/'cron-job.txt').write_text(run(['logs','job/'+trace['scheduled_job']]))
    print('Automatically scheduled and completed:',trace['scheduled_job'],flush=True)
    break
  time.sleep(5)
 else: raise RuntimeError('No automatically scheduled successful Job within 240 seconds')
finally:
 run(['patch','cronjob','venue-report-daily','--type=merge','-p',json.dumps({'spec':{'schedule':original['spec']['schedule']}})])
 restored=json.loads(run(['get','cronjob','venue-report-daily','-o','json']))
 (p/'cron-restored.json').write_text(json.dumps(restored,indent=2)+'\n')
 trace['restored_at']=now()
 trace['restored_schedule']=restored['spec']['schedule']
 (p/'cron-timeline.json').write_text(json.dumps(trace,indent=2)+'\n')
 print('Restored schedule:',trace['restored_schedule'],flush=True)
