import json, pymysql, time, datetime, decimal, math
from flask import Flask, request
import yaml

app = Flask(__name__)

with open("config.yml", "r") as file:
    config = yaml.safe_load(file)
    db_config = config['mysql']

USER = 'hpatel'                       
AUTH_TABLE = USER + '_auth'          
LOG_TABLE = USER + '_api_logs'      
DATA_TABLE = 'class_datapoints'     
MAX_ROWS = 500


COLUMNS = ('`dpid`, `date_time`, `hex`, `flight_num`, `squawk`, `lat`, `lon`, '
           'ST_AsText(`geo_point`) AS `geo_point_text`, `fid`, `gs`, `alt_gps`, `alt_baro`, `cat`, `track`, `nav_heading`')


def create_tables():
    """Create the auth and log tables if they are missing and make sure the key 123 exists.
    Safe to run every time the API starts."""
    conn = pymysql.connect(**db_config)
    cur = conn.cursor()


    sql = f'''
    CREATE TABLE IF NOT EXISTS `{AUTH_TABLE}` (
      `aid` int NOT NULL AUTO_INCREMENT PRIMARY KEY,
      `token` varchar(50) NOT NULL UNIQUE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    '''
    cur.execute(sql)


    sql = f'''
    CREATE TABLE IF NOT EXISTS `{LOG_TABLE}` (
      `lid` int NOT NULL AUTO_INCREMENT PRIMARY KEY,
      `endpoint` varchar(50) NOT NULL,
      `token` varchar(100) NULL,
      `code` int NOT NULL,
      `msg` varchar(255) NOT NULL,
      `dt` datetime NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
    '''
    cur.execute(sql)


    sql = f'INSERT IGNORE INTO `{AUTH_TABLE}` (`token`) VALUES (%s);'
    cur.execute(sql, ('123',))
    conn.close()



def auth(token):
    """True if the key is in the auth table (the table only holds 123)."""
    if token is None:
        return False
    conn = pymysql.connect(**db_config)
    cur = conn.cursor(pymysql.cursors.DictCursor)
    sql = f'SELECT * FROM `{AUTH_TABLE}` WHERE `token` = %s;'
    cur.execute(sql, (token,))
    results = cur.fetchall()
    conn.close()
    return len(results) == 1


def log(token, endpoint, code, msg):
    conn = pymysql.connect(**db_config)
    cur = conn.cursor(pymysql.cursors.DictCursor)
    sql = f'INSERT INTO `{LOG_TABLE}` (`endpoint`,`token`,`code`,`msg`,`dt`) VALUES (%s,%s,%s,%s,%s);'
    dt = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if token is not None:
        token = token[:100]
    cur.execute(sql, (endpoint, token, code, msg[:255], dt))
    conn.close()


def new_res(req):
    """Every response starts with these 4 keys. code 0 = failed until we say otherwise."""
    res = {}
    res['code'] = 0
    res['msg'] = ''
    res['req'] = req
    res['sqltime'] = 0
    return res


def reply(res, token):
    """Log the request and send the JSON back."""
    log(token, res['req'], res['code'], res['msg'])
    return json.dumps(res, indent=4)


def query(sql, params):
    """Run a SELECT. Returns the rows and how many seconds the SQL took."""
    conn = pymysql.connect(**db_config)
    cur = conn.cursor(pymysql.cursors.DictCursor)
    start = time.time()
    cur.execute(sql, params)
    rows = cur.fetchall()
    sqltime = round(time.time() - start, 4)
    conn.close()
    return rows, sqltime


def parse_date(text):
    """'2022-11-23 05:28:10' (or with a T) -> datetime, or None if it is missing / not a date."""
    if text is None:
        return None
    text = text.strip().replace('T', ' ')
    try:
        return datetime.datetime.strptime(text, '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return None


def parse_polygon(text):
    """'-74 42,-75 39,-74 41,-74 42' -> 'Polygon((-74.0 42.0,...))', or None if it is not a closed polygon."""
    if text is None:
        return None
    points = []
    for p in text.split(','):
        xy = p.split()
        if len(xy) != 2:
            return None
        try:
            x = float(xy[0])
            y = float(xy[1])
        except ValueError:
            return None
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        points.append(f'{x} {y}')
    if len(points) < 4 or points[0] != points[-1]:       
        return None
    return 'Polygon((' + ','.join(points) + '))'


def clean(row):
    """Make a database row JSON friendly (dates -> text, Decimal -> float, binary geometry dropped)."""
    out = {}
    for k, v in row.items():
        if isinstance(v, (datetime.datetime, datetime.date)):
            out[k] = v.strftime('%Y-%m-%d %H:%M:%S')
        elif isinstance(v, decimal.Decimal):
            out[k] = float(v)
        elif isinstance(v, (bytes, bytearray)):
            continue                     
        else:
            out[k] = v
    return out



@app.route("/", methods=['GET'])
def root():
    res = new_res('/')
    res['msg'] = 'No endpoint specified'
    return json.dumps(res, indent=4)


@app.route("/getData", methods=['GET'])
def getData():
    res = new_res('/getData')
    token = request.args.get('key')
    if not auth(token):
        res['msg'] = 'auth error: a valid key is required'
        return reply(res, token)

    start = parse_date(request.args.get('start'))
    end = parse_date(request.args.get('end'))
    if start is None or end is None:
        res['msg'] = 'start and end are required, format YYYY-MM-DD HH:MM:SS'
        return reply(res, token)
    if start > end:
        res['msg'] = 'start must not be after end'
        return reply(res, token)

    sql = f'''SELECT {COLUMNS} FROM `{DATA_TABLE}`
              WHERE `date_time` BETWEEN %s AND %s ORDER BY `date_time` LIMIT 0,{MAX_ROWS};'''
    try:
        rows, res['sqltime'] = query(sql, (start, end))
    except Exception as e:
        print(e)
        res['msg'] = 'database error'
        return reply(res, token)

    datapoints = []
    for row in rows:
        datapoints.append(clean(row))
    res['code'] = 1
    res['msg'] = 'ok'
    res['num_results'] = len(datapoints)
    res['datapoints'] = datapoints
    return reply(res, token)


@app.route("/countInPolygon", methods=['GET'])
def countInPolygon():
    res = new_res('/countInPolygon')
    token = request.args.get('key')
    if not auth(token):
        res['msg'] = 'auth error: a valid key is required'
        return reply(res, token)

    wkt = parse_polygon(request.args.get('polygon'))
    if wkt is None:
        res['msg'] = 'polygon is required: closed list of "x y" points like -74 42,-75 39,-74 41,-74 42'
        return reply(res, token)

    sql = f'SELECT COUNT(*) AS `num` FROM `{DATA_TABLE}` WHERE ST_Within(`geo_point`, ST_GeomFromText(%s, 0));'
    try:
        rows, res['sqltime'] = query(sql, (wkt,))
    except Exception as e:
        print(e)
        res['msg'] = 'database error'
        return reply(res, token)

    res['code'] = 1
    res['msg'] = 'ok'
    res['count'] = rows[0]['num']
    return reply(res, token)


@app.route("/getAvgSpeedByFlight", methods=['GET'])
def getAvgSpeedByFlight():
    res = new_res('/getAvgSpeedByFlight')
    token = request.args.get('key')
    if not auth(token):
        res['msg'] = 'auth error: a valid key is required'
        return reply(res, token)


    start_text = request.args.get('start') or None
    end_text = request.args.get('end') or None
    start = parse_date(start_text)
    end = parse_date(end_text)
    if (start_text is not None and start is None) or (end_text is not None and end is None):
        res['msg'] = 'start and end must look like YYYY-MM-DD HH:MM:SS'
        return reply(res, token)

    where = []
    params = []
    if start is not None:
        where.append('`date_time` >= %s')
        params.append(start)
    if end is not None:
        where.append('`date_time` <= %s')
        params.append(end)
    sql = f'SELECT `flight_num`, AVG(`gs`) AS `avg_speed` FROM `{DATA_TABLE}` '
    if len(where) > 0:
        sql += 'WHERE ' + ' AND '.join(where) + ' '
    sql += f'GROUP BY `flight_num` ORDER BY `flight_num` LIMIT 0,{MAX_ROWS};'
    try:
        rows, res['sqltime'] = query(sql, tuple(params))
    except Exception as e:
        print(e)
        res['msg'] = 'database error'
        return reply(res, token)

    flights = []
    for row in rows:
        speed = None
        if row['avg_speed'] is not None:
            speed = round(float(row['avg_speed']), 2)
        flights.append({'flight_num': row['flight_num'], 'avg_speed': speed})
    res['code'] = 1
    res['msg'] = 'ok'
    res['num_results'] = len(flights)
    res['flights'] = flights
    return reply(res, token)


if __name__ == "__main__":
    create_tables()
    app.run(host='127.0.0.1', port=5000, debug=True)
