import requests, json

BASE = 'http://127.0.0.1:5000'


def call(path, params):
    r = requests.get(BASE + path, params=params)
    return json.loads(r.text)


tests = [
    ('getData ok',              '/getData', {'key': '123', 'start': '2022-11-23 05:28:10', 'end': '2022-11-23 05:28:15'}, 1),
    ('getData wrong key',       '/getData', {'key': '999', 'start': '2022-11-23 05:28:10', 'end': '2022-11-23 05:28:15'}, 0),
    ('getData no key',          '/getData', {'start': '2022-11-23 05:28:10', 'end': '2022-11-23 05:28:15'}, 0),
    ('getData no end',          '/getData', {'key': '123', 'start': '2022-11-23 05:28:10'}, 0),
    ('getData bad date',        '/getData', {'key': '123', 'start': 'yesterday', 'end': '2022-11-23 05:28:15'}, 0),
    ('getData start after end', '/getData', {'key': '123', 'start': '2022-11-23 06:00:00', 'end': '2022-11-23 05:00:00'}, 0),

    ('countInPolygon ok',       '/countInPolygon', {'key': '123', 'polygon': '-74 42,-75 39,-74 41,-74 42'}, 1),
    ('countInPolygon whole world', '/countInPolygon', {'key': '123', 'polygon': '-180 -90,180 -90,180 90,-180 90,-180 -90'}, 1),
    ('countInPolygon wrong key', '/countInPolygon', {'key': '999', 'polygon': '-74 42,-75 39,-74 41,-74 42'}, 0),
    ('countInPolygon no polygon', '/countInPolygon', {'key': '123'}, 0),
    ('countInPolygon not closed', '/countInPolygon', {'key': '123', 'polygon': '-74 42,-75 39,-74 41'}, 0),
    ('countInPolygon not numbers', '/countInPolygon', {'key': '123', 'polygon': 'a b,c d,e f,a b'}, 0),

    ('avgSpeed ok with dates',  '/getAvgSpeedByFlight', {'key': '123', 'start': '2022-11-23 05:00:00', 'end': '2022-11-23 08:00:00'}, 1),
    ('avgSpeed ok no dates',    '/getAvgSpeedByFlight', {'key': '123'}, 1),
    ('avgSpeed only start',     '/getAvgSpeedByFlight', {'key': '123', 'start': '2022-11-23 05:00:00'}, 1),
    ('avgSpeed bad date',       '/getAvgSpeedByFlight', {'key': '123', 'start': 'nope'}, 0),
    ('avgSpeed wrong key',      '/getAvgSpeedByFlight', {'key': '1234'}, 0),
]

passed = 0
for name, path, params, expected in tests:
    resp = call(path, params)
    ok = resp['code'] == expected and resp['req'] == path
    if ok:
        passed += 1
    print('PASS' if ok else 'FAIL', '|', name, '| code', resp['code'], '|', resp['msg'], '| sqltime', resp['sqltime'])

print()
print(passed, 'of', len(tests), 'tests passed')

resp = call('/getData', {'key': '123', 'start': '2022-11-23 05:28:10', 'end': '2022-11-23 05:28:15'})
print(resp['num_results'], 'datapoints from getData')
if resp['num_results'] > 0:
    print(resp['datapoints'][0])

resp = call('/countInPolygon', {'key': '123', 'polygon': '-74 42,-75 39,-74 41,-74 42'})
print('points in polygon:', resp['count'])


resp = call('/countInPolygon', {'key': '123', 'polygon': '-180 -90,180 -90,180 90,-180 90,-180 -90'})
print('whole world:', resp['count'], '(table had 400002 rows)', 'PASS' if resp['count'] == 400002 else 'CHECK')

resp = call('/getAvgSpeedByFlight', {'key': '123', 'start': '2022-11-23 05:00:00', 'end': '2022-11-23 08:00:00'})
print(resp['num_results'], 'flights')
n = 0
while n < len(resp['flights']) and n < 5:
    print(resp['flights'][n]['flight_num'], resp['flights'][n]['avg_speed'])
    n += 1
