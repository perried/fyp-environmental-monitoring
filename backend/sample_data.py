"""Persist the former 240-site UI demonstration as labelled database fixtures.

Run: python backend/sample_data.py. Re-running never resets saved operator edits.
"""
import hashlib
import json
from datetime import datetime, timedelta

from store import Store, insert, now, timestamp, integer, Conflict, UNITS

REFERENCE = '2026-09-08T08:30:00.000000Z'


def seed_samples(store, count=240):
    integer(count, 'count', 1, 240)
    seed_id = f'fleet-v1-{count}'
    reference = datetime.fromisoformat(REFERENCE.replace('Z','+00:00'))
    at = lambda minutes: timestamp((reference-timedelta(minutes=minutes)).isoformat())
    created = now()
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM sample_seed WHERE seed_id=?', (seed_id,)).fetchone():
            return {'seeded':False,'sites':count,'reference_at':REFERENCE}
        for n in range(1,count+1):
            if db.execute('SELECT 1 FROM site WHERE site_id=?', (f'SAMPLE-SITE-{n:03}',)).fetchone():
                raise Conflict('A sample identifier already exists without a completed seed. No records were changed.')
        for n in range(1,count+1):
            site_id, node_id = f'SAMPLE-SITE-{n:03}', f'SAMPLE-NODE-{n:03}'
            stale = n==3 or n>=237
            observed = at(5 if stale else 0)
            temp = round(33.2+n*.3,1) if n<=6 else round(23+n%22/10,1)
            humidity = 63+n%4 if 5<=n<=8 else 42+n%12
            smoke = int(n==1)
            mains = int(n not in (2,3,6,7,8,9,10,11))
            insert(db,'site',{'site_id':site_id,'site_name':f'Sample equipment room {n:03}','region':['Southern','Central','Northern'][(n-1)%3], 'location':'Demonstration fleet','description':'Stored sample snapshot; not a deployed site.','created_at':created,'data_source':'sample','sample_reference_at':REFERENCE})
            insert(db,'node',{'node_id':node_id,'site_id':site_id,'node_name':f'Sample ESP32 {n:03}','firmware_version':'sample-1.0','last_seen':observed})
            settings={'temperature':32,'humidity_low':30,'humidity_high':60}
            insert(db,'site_settings',{'site_id':site_id,**settings,'updated_at':created})
            store.apply_node_limits(db,node_id,settings)
            channels=[('TEMP01','temperature','DHT22',temp),('TEMP02','temperature','DS18B20',round(temp+.2,1)),('HUM01','humidity','DHT22',humidity),('SMK01','smoke','MQ-2',smoke),('PWR01','power','Mains detector',mains),('BAT01','battery_voltage','Battery monitor',8.1 if mains else 7.4),('CUR01','current','Current monitor',.180 if mains else .160)]
            def delivery(message_id,kind,event_time,priority=3,replayed=False):
                payload={'message_id':message_id,'node_id':node_id,'message_type':kind,'event_time':event_time,'priority':priority,'sample':True}
                encoded=json.dumps(payload,sort_keys=True).encode()
                received=timestamp((datetime.fromisoformat(event_time.replace('Z','+00:00'))+timedelta(seconds=120 if replayed else 1)).isoformat())
                insert(db,'message_delivery',{'message_id':message_id,'node_id':node_id,'message_type':kind,'priority':priority,'qos':2 if priority==1 else 1,'aggregation_method':'raw','payload_bytes':len(encoded),'event_time':event_time,'received_at':received,'replayed':int(replayed),'payload_hash':hashlib.sha256(encoded).hexdigest()})
                return received
            for suffix,kind,model,value in channels:
                sensor_id=f'{node_id}-{suffix}'
                insert(db,'sensor',{'sensor_id':sensor_id,'node_id':node_id,'sensor_type':kind,'model':model,'unit':UNITS[kind],'validation_group':'TEMP_ROOM' if kind=='temperature' else None})
                insert(db,'latest_reading',{'sensor_id':sensor_id,'event_time':observed,'received_at':observed,'value':value,'aggregation_method':'raw'})
                # One-day series plus dense recent points. Fixed stored time, never regenerated on read.
                ages=sorted(set([i*60 for i in range(25)]+[i*5 for i in range(13)]))
                onset=2 if kind=='smoke' else 6+n%12
                for age in ages:
                    if stale and age<5:
                        continue
                    old=age>onset
                    reading=(24.2 if suffix=='TEMP02' else 24) if old and kind=='temperature' and temp>32 else 45 if old and kind=='humidity' and humidity>60 else 0 if old and kind=='smoke' else 1 if old and kind=='power' else value
                    for method in (('raw',) if kind in ('smoke','power') else ('raw','60s','300s')):
                        aggregate=method!='raw'
                        insert(db,'sample_telemetry',{'sensor_id':sensor_id,'event_time':at(age),'aggregation_method':method,'value':None if aggregate else reading,'min_value':reading if aggregate else None,'max_value':reading if aggregate else None,'avg_value':reading if aggregate else None,'sample_count':(12 if method=='60s' else 60) if aggregate else 1,'window_seconds':int(method[:-1]) if aggregate else 0})
                delivery(f'{node_id}-{suffix}-latest','telemetry',observed)
            conditions=[]
            if temp>32:conditions.append(('HIGH_TEMPERATURE','CRITICAL',2,'temperature',temp))
            if humidity>60:conditions.append(('HIGH_HUMIDITY','WARNING',2,'humidity',humidity))
            if smoke:conditions.append(('SMOKE','CRITICAL',1,'smoke',1))
            if not mains:conditions.append(('POWER_LOSS','CRITICAL',1,'power',0))
            for kind,severity,priority,parameter,value in conditions:
                alert_id=f'{node_id}-{kind}'
                event_time=at(2 if kind=='SMOKE' else 6+n%12)
                received=delivery(alert_id+'-message','alert',event_time,priority,replayed=n==6)
                insert(db,'alert',{'alert_id':alert_id,'node_id':node_id,'alert_type':kind,'severity':severity,'priority':priority,'message':f'Sample: {kind.lower().replace("_"," ")} in equipment room {n:03}.','event_time':event_time,'received_at':received})
                if parameter=='temperature':
                    insert(db,'actuator_event',{'event_id':alert_id+'-fan','node_id':node_id,'trigger_alert_id':alert_id,'actuator_type':'fan','action':'ON','reason':'Sample local response to high temperature','event_time':event_time})
                    insert(db,'alarm_evaluation',{'evaluation_id':alert_id+'-evaluation','node_id':node_id,'parameter':'temperature','started_at':at(7+n%12),'decided_at':event_time,'primary_value':value,'validation_value':round(value+.2,1),'decision':severity,'reason':'Sample: two sensors agree after 60 seconds','alert_id':alert_id})
            if stale:
                insert(db,'link_event',{'event_id':node_id+'-link-down','node_id':node_id,'event_type':'LINK_DOWN','event_time':at(5),'details':'Sample communication outage; later readings are unavailable.'})
            elif n==6:
                insert(db,'link_event',{'event_id':node_id+'-restored','node_id':node_id,'event_type':'LINK_RESTORED','event_time':at(10),'details':'Sample link restoration followed by replay.'})
        insert(db,'sample_seed',{'seed_id':seed_id,'reference_at':REFERENCE,'created_at':created})
    return {'seeded':True,'sites':count,'reference_at':REFERENCE}


if __name__=='__main__':
    from server import load_env
    load_env()
    print(json.dumps(seed_samples(Store())))
