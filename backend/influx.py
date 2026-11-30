"""InfluxDB 2.x HTTP adapter. Outbox retries are safe at the original point timestamp."""
import csv
import io
import json
import os
import urllib.parse
import urllib.request


class Influx:
    def __init__(self):
        self.url = os.getenv('INFLUX_URL', 'http://127.0.0.1:8086').rstrip('/')
        self.org = os.getenv('INFLUX_ORG', 'cems')
        self.bucket = os.getenv('INFLUX_BUCKET', 'telemetry')
        self.token = os.getenv('INFLUX_TOKEN', '')

    def request(self, path, data, content_type, accept='application/json'):
        if not self.token:
            raise ConnectionError('InfluxDB is not configured. Set INFLUX_TOKEN in backend/.env.')
        request = urllib.request.Request(self.url + path, data=data, headers={
            'Authorization': 'Token ' + self.token, 'Content-Type': content_type, 'Accept': accept})
        with urllib.request.urlopen(request, timeout=8) as response:
            return response.read()

    def flush(self, store):
        # A single worker sends at most 100 pending measurements in receipt order.
        with store.connect() as db:
            rows = db.execute('SELECT message_id,line FROM telemetry_outbox ORDER BY rowid LIMIT 100').fetchall()
        if not rows:
            return 0
        try:
            self.request('/api/v2/write?' + urllib.parse.urlencode({'org': self.org, 'bucket': self.bucket, 'precision': 'us'}),
                         '\n'.join(r['line'] for r in rows).encode(), 'text/plain; charset=utf-8')
        except Exception as exc:
            with store.connect() as db:
                db.executemany('UPDATE telemetry_outbox SET attempts=attempts+1,last_error=? WHERE message_id=?',
                               [(type(exc).__name__, r['message_id']) for r in rows])
            return 0
        with store.connect() as db:
            db.executemany('DELETE FROM telemetry_outbox WHERE message_id=?', [(r['message_id'],) for r in rows])
        return len(rows)

    def history(self, sensor_id, hours, method):
        # Identifiers are validated by the caller; JSON string literals also protect Flux syntax.
        query = f'''from(bucket: {json.dumps(self.bucket)})
 |> range(start: -{hours}h)
 |> filter(fn: (r) => r._measurement == "telemetry" and r.sensor_id == {json.dumps(sensor_id)} and r.aggregation_method == {json.dumps(method)})
 |> pivot(rowKey:["_time"], columnKey:["_field"], valueColumn:"_value")
 |> group()
 |> sort(columns:["_time"], desc:true)
 |> limit(n:1000)'''
        raw = self.request('/api/v2/query?' + urllib.parse.urlencode({'org': self.org}),
                           json.dumps({'query': query, 'dialect': {'annotations': []}}).encode(), 'application/json', 'text/csv')
        return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig').strip())))
