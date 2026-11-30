import json, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'backend'))
from store import Store, now
from server import DashboardServer, handler_for
from influx import Influx
with tempfile.TemporaryDirectory() as folder:
 store=Store(Path(folder)/'preview.db');store.seed()
 store.metadata('site',{'site_name':'OBJECTIVE2 SOFTWARE PREVIEW'},'SITE001')
 store.ingest(json.dumps(dict(message_id='PREVIEW-open',node_id='NODE001',message_type='alert',alert_id='PREVIEW',alert_type='SMOKE',severity='EMERGENCY',priority=1,event_time=now(),clock_quality='unknown',event_uptime_ms=1200,simulated=True,message='SIMULATED: queued fire alert received after reconnection.')))
 server=DashboardServer(('127.0.0.1',18767),handler_for(store,Influx()))
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
