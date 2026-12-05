#!/usr/bin/env python3
"""Volvo2MQTT – LoxBerry plugin daemon.

Reads the energy state of your own Volvo through the official Volvo Cars Energy API v2
(battery level, range, charger connection, charging status, charging type and power) and
publishes it to MQTT (retained), so the LoxBerry MQTT Gateway can pass it to the Loxone Miniserver.
Read-only: no location, no commands, the car is never woken up (the API serves cloud data).

Sign-in: OAuth 2.0 authorization code with PKCE (Volvo ID). Each user registers their own app on
developer.volvocars.com (VCC API key, client ID, client secret). The refresh token is kept in
tokens.json (0600) next to the config and renewed automatically.

  volvo2mqtt.py               run the service loop
  volvo2mqtt.py --once        one poll, then exit
  volvo2mqtt.py --auth-url    print the Volvo ID sign-in URL (stores PKCE verifier and state)
  volvo2mqtt.py --exchange    read the callback URL from stdin, exchange the code for tokens

Only the Python standard library is used (incl. a minimal MQTT 3.1.1 publisher).
The config file is re-read whenever it changes, so the web UI never needs to restart the service.
"""
import base64
import hashlib
import json
import os
import secrets
import signal
import socket
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PLUGIN = 'volvo2mqtt'
VERSION = '0.3.0'
LBHOME = os.environ.get('LBHOMEDIR', '/opt/loxberry')
CFGDIR = os.environ.get('VOLVO2MQTT_CFGDIR', f'{LBHOME}/config/plugins/{PLUGIN}')
DATADIR = os.environ.get('VOLVO2MQTT_DATADIR', f'{LBHOME}/data/plugins/{PLUGIN}')
CFG = f'{CFGDIR}/{PLUGIN}.json'
TOKENS = f'{CFGDIR}/tokens.json'
PKCE = f'{DATADIR}/pkce.json'
STATE = f'{DATADIR}/state.json'
LBGENERAL = f'{LBHOME}/config/system/general.json'
UA = f'volvo2mqtt/{VERSION} (LoxBerry plugin)'
ISS = 'https://auth.volvocars.com/realms/volvocars/protocol/openid-connect'
API = 'https://api.volvocars.com'
SCOPE = 'openid energy:state:read energy:capability:read'
LOCATION_SCOPE = 'location:read'
DEFAULT_REDIRECT = 'https://lubosstrejcek.github.io/LoxBerry-Plugin-Volvo2MQTT/callback.html'
DEFAULTS = {
    'enabled': True,
    'vcc_api_key': '',       # VCC API key (primary) of your app on developer.volvocars.com
    'client_id': '',
    'client_secret': '',
    'redirect_uri': DEFAULT_REDIRECT,
    'vin': '',               # VIN of the car (17 characters)
    'use_location': True,    # also read the Location API (scope location:read) -> at_home
    'home_lat': '',          # home position (decimal degrees); empty = not set
    'home_lon': '',
    'home_radius_m': 200,    # distance from home that still counts as "at home"
    'interval': 120,         # seconds between polls (min 60)
    'topic': 'volvo',        # MQTT base topic
    'mqtt_host': '',         # empty = LoxBerry MQTT settings
    'mqtt_port': 0,
    'mqtt_user': '',
    'mqtt_pass': '',
    'loglevel': 6,
}

RUN = True
ERR_SINCE = None   # time of the first failed poll in a row (for status/alert)
ALERT_AFTER = 1800  # s of continuous errors before status/alert = 1
SIGNIN_WARN_DAYS = 14


def load_conf():
    c = dict(DEFAULTS)
    try:
        with open(CFG, encoding='utf-8') as f:
            c.update(json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f'<ERROR> cannot read config {CFG}: {e}', flush=True)
    try:
        c['interval'] = max(60, int(c.get('interval') or 120))
    except (TypeError, ValueError):
        c['interval'] = 120
    c['topic'] = (c.get('topic') or 'volvo').strip('/ ')
    c['vin'] = ''.join(ch for ch in str(c.get('vin') or '').upper() if ch.isalnum())
    c['redirect_uri'] = (c.get('redirect_uri') or DEFAULT_REDIRECT).strip()
    for k in ('home_lat', 'home_lon'):
        try:
            c[k] = float(c[k]) if str(c.get(k, '')).strip() != '' else None
        except (TypeError, ValueError):
            c[k] = None
    try:
        c['home_radius_m'] = max(20, int(c.get('home_radius_m') or 200))
    except (TypeError, ValueError):
        c['home_radius_m'] = 200
    c['use_location'] = bool(c.get('use_location'))
    return c


def wanted_scope():
    return SCOPE + (' ' + LOCATION_SCOPE if CONF.get('use_location') else '')


CONF = load_conf()


def log(level, msg):
    # LoxBerry loglevels: 3 error, 4 warning, 6 info, 7 debug
    names = {3: 'ERROR', 4: 'WARNING', 6: 'INFO', 7: 'DEBUG'}
    try:
        lim = int(CONF.get('loglevel', 6))
    except (TypeError, ValueError):
        lim = 6
    if level <= lim:
        print(f'<{names.get(level, "INFO")}> {time.strftime("%Y-%m-%d %H:%M:%S")} {msg}', flush=True)


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def write_json(path, obj, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


# ---------------------------------------------------------------- MQTT (3.1.1, QoS 0, retained)

def _enc_str(s):
    b = s.encode('utf-8')
    return struct.pack('!H', len(b)) + b


def _rem_len(n):
    out = b''
    while True:
        d = n % 128
        n //= 128
        out += bytes([d | (0x80 if n else 0)])
        if not n:
            return out


def mqtt_settings():
    host = CONF.get('mqtt_host')
    port = int(CONF.get('mqtt_port') or 0)
    user, pw = CONF.get('mqtt_user'), CONF.get('mqtt_pass')
    if not host:
        try:
            with open(LBGENERAL, encoding='utf-8') as f:
                m = json.load(f).get('Mqtt', {})
            host = m.get('Brokerhost') or 'localhost'
            port = port or int(m.get('Brokerport') or 1883)
            user = user or m.get('Brokeruser') or ''
            pw = pw or m.get('Brokerpass') or ''
        except Exception:
            host = 'localhost'
    return host, port or 1883, user, pw


def mqtt_publish(messages):
    """messages: list of (topic, payload). One connection per batch, retained, QoS 0."""
    host, port, user, pw = mqtt_settings()
    flags = 0x02  # clean session
    payload = _enc_str(f'{PLUGIN}-{os.getpid()}')
    if user:
        flags |= 0x80
        payload += _enc_str(user)
        if pw:
            flags |= 0x40
            payload += _enc_str(pw)
    var = _enc_str('MQTT') + bytes([4, flags]) + struct.pack('!H', 60)
    pkt = bytes([0x10]) + _rem_len(len(var) + len(payload)) + var + payload
    with socket.create_connection((host, port), timeout=10) as s:
        s.sendall(pkt)
        ack = s.recv(4)
        if len(ack) < 4 or ack[0] != 0x20 or ack[3] != 0:
            raise ConnectionError(f'MQTT CONNACK refused ({ack.hex()})')
        for topic, value in messages:
            body = _enc_str(topic) + str(value).encode('utf-8')
            s.sendall(bytes([0x31]) + _rem_len(len(body)) + body)  # PUBLISH QoS0 retain
        s.sendall(b'\xe0\x00')  # DISCONNECT


# ---------------------------------------------------------------- Volvo ID (OAuth 2.0 + PKCE)

class Unauthorized(Exception):
    pass


def _clean(d):
    """Error details without any token values."""
    return {k: v for k, v in (d or {}).items() if 'token' not in k}


def token_request(data):
    cid, sec = (CONF.get('client_id') or '').strip(), (CONF.get('client_secret') or '').strip()
    if not cid or not sec:
        raise Unauthorized('client ID / client secret not configured')
    basic = base64.b64encode(f'{cid}:{sec}'.encode()).decode()
    req = urllib.request.Request(ISS + '/token', data=urllib.parse.urlencode(data).encode(), method='POST',
                                 headers={'User-Agent': UA, 'Accept': 'application/json',
                                          'Content-Type': 'application/x-www-form-urlencoded',
                                          'Authorization': 'Basic ' + basic})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=30).read())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read() or b'{}')
        except ValueError:
            body = {}
        if e.code in (400, 401):
            raise Unauthorized(f'token endpoint HTTP {e.code} {_clean(body)}')
        raise RuntimeError(f'token endpoint HTTP {e.code} {_clean(body)}')


def store_tokens(t):
    now = int(time.time())
    old = read_json(TOKENS)
    tok = {
        'access_token': t['access_token'],
        'access_expires_at': now + int(t.get('expires_in') or 300) - 30,
        'refresh_token': t.get('refresh_token') or old.get('refresh_token', ''),
        'refresh_expires_at': (now + int(t['refresh_expires_in'])) if t.get('refresh_expires_in')
        else old.get('refresh_expires_at', 0),
        'scope': t.get('scope') or old.get('scope', ''),
        'signed_in_at': old.get('signed_in_at') or now,
        'refreshed_at': now,
    }
    write_json(TOKENS, tok)
    return tok


def access_token(force=False):
    tok = read_json(TOKENS)
    if not tok.get('refresh_token'):
        raise Unauthorized('not signed in with Volvo ID')
    if not force and tok.get('access_token') and tok.get('access_expires_at', 0) > time.time():
        return tok['access_token']
    try:
        t = token_request({'grant_type': 'refresh_token', 'refresh_token': tok['refresh_token']})
    except Unauthorized as e:
        raise Unauthorized(f'refresh failed, sign in again ({e})')
    if 'access_token' not in t:
        raise RuntimeError(f'refresh: unexpected answer {_clean(t)}')
    return store_tokens(t)['access_token']


def cmd_auth_url():
    cid = (CONF.get('client_id') or '').strip()
    if not cid:
        sys.exit('client ID not configured')
    ver = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip('=')
    chal = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).decode().rstrip('=')
    st = secrets.token_urlsafe(16)
    write_json(PKCE, {'verifier': ver, 'state': st, 'time': int(time.time()), 'redirect_uri': CONF['redirect_uri']})
    print(ISS + '/auth?' + urllib.parse.urlencode({
        'response_type': 'code', 'client_id': cid, 'redirect_uri': CONF['redirect_uri'], 'scope': wanted_scope(),
        'state': st, 'code_challenge': chal, 'code_challenge_method': 'S256'}))


def cmd_exchange(url):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url.strip()).query))
    pk = read_json(PKCE)
    if not pk:
        sys.exit('ERROR: no sign-in in progress - start it again')
    if time.time() - pk.get('time', 0) > 900:
        sys.exit('ERROR: sign-in expired - start it again')
    if q.get('error'):
        sys.exit(f'ERROR: Volvo ID returned {q.get("error")} {q.get("error_description", "")}')
    if not q.get('code') or q.get('state') != pk.get('state'):
        sys.exit('ERROR: the pasted address does not belong to the sign-in started here')
    try:
        t = token_request({'grant_type': 'authorization_code', 'code': q['code'],
                           'redirect_uri': pk.get('redirect_uri') or CONF['redirect_uri'],
                           'code_verifier': pk['verifier']})
    except Exception as e:
        sys.exit(f'ERROR: {e}')
    if 'refresh_token' not in t:
        sys.exit(f'ERROR: no refresh token in answer {_clean(t)}')
    old = read_json(TOKENS)
    old.pop('signed_in_at', None)
    write_json(TOKENS, old)
    tok = store_tokens(t)
    os.remove(PKCE)
    days = max(0, (tok['refresh_expires_at'] - int(time.time())) // 86400)
    print(f'OK: signed in, scope "{tok["scope"]}", sign-in valid for {days} days without use')


# ---------------------------------------------------------------- Energy API v2

def api_get(path):
    key = (CONF.get('vcc_api_key') or '').strip()
    if not key:
        raise Unauthorized('VCC API key not configured')
    for attempt in (1, 2):
        req = urllib.request.Request(API + path, headers={
            'User-Agent': UA, 'Accept': 'application/json', 'vcc-api-key': key,
            'Authorization': 'Bearer ' + access_token(force=attempt == 2)})
        try:
            return json.loads(urllib.request.urlopen(req, timeout=30).read())
        except urllib.error.HTTPError as e:
            body = e.read()[:300].decode('utf-8', 'replace')
            if e.code == 401 and attempt == 1:
                continue  # access token rejected - refresh once and retry
            if e.code in (401, 403):
                raise Unauthorized(f'Energy API HTTP {e.code}: {body}')
            raise RuntimeError(f'Energy API HTTP {e.code}: {body}')


def _val(d, k):
    x = (d or {}).get(k) or {}
    return x.get('value') if x.get('status', 'OK') == 'OK' else None


def _kw(d, k):
    x = (d or {}).get(k) or {}
    if x.get('status', 'OK') != 'OK' or x.get('value') is None:
        return None
    try:
        v = float(x['value'])
    except (TypeError, ValueError):
        return None
    unit = str(x.get('unit') or '').lower()
    return round(v / 1000, 3) if unit in ('w', 'watt', 'watts') else v


def newest(d):
    ts = [x.get('updatedAt') for x in (d or {}).values() if isinstance(x, dict) and x.get('updatedAt')]
    return max(ts) if ts else None


def to_epoch(s):
    if not s:
        return None
    try:
        return int(time.mktime(time.strptime(str(s)[:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone)
    except ValueError:
        return None


def distance_m(lat1, lon1, lat2, lon2):
    import math
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def read_location():
    """Returns (dict or None, error text). Never raises - location is optional."""
    if not CONF.get('use_location'):
        return None, ''
    if LOCATION_SCOPE not in (read_json(TOKENS).get('scope') or ''):
        return None, 'sign in again to allow location (scope location:read missing)'
    try:
        d = api_get(f'/location/v1/vehicles/{CONF["vin"]}/location')
    except Exception as e:
        return None, f'{type(e).__name__}: {e}'[:200]
    f = d.get('data') or {}
    c = (f.get('geometry') or {}).get('coordinates') or []
    if len(c) < 2:
        return None, 'no position in answer'
    pr = f.get('properties') or {}
    return {'lon': float(c[0]), 'lat': float(c[1]), 'heading': pr.get('heading'),
            'updated': pr.get('timestamp') or ''}, ''


def build_messages(d, ok, err, loc=None, loc_err=''):
    t = CONF['topic']
    tok = read_json(TOKENS)
    exp = tok.get('refresh_expires_at') or 0
    days = max(0, (exp - int(time.time())) // 86400) if exp else ''
    msgs = [(f'{t}/status/ok', 1 if ok else 0), (f'{t}/status/error', err or ''),
            (f'{t}/status/lastpoll', int(time.time())), (f'{t}/status/signin_days_left', days),
            (f'{t}/status/location_error', loc_err or ''),
            (f'{t}/status/alert', 1 if ERR_SINCE and time.time() - ERR_SINCE >= ALERT_AFTER
             else (2 if days != '' and days < SIGNIN_WARN_DAYS else 0))]
    if not ok:
        return msgs
    conn = _val(d, 'chargerConnectionStatus') or ''
    st = _val(d, 'chargingStatus') or ''
    typ = _val(d, 'chargingType') or ''
    upd = newest(d)
    vals = {
        'battery_level_pct': _val(d, 'batteryChargeLevel'),
        'range_km': _val(d, 'electricRange'),
        'charger_connection': conn,
        'plugged_in': 1 if conn == 'CONNECTED' else 0,
        'charging_status': st,
        'charging': 1 if st == 'CHARGING' else 0,
        'charging_type': typ,
        'charging_ac': 1 if st == 'CHARGING' and typ == 'AC' else 0,
        'charger_power_status': _val(d, 'chargerPowerStatus') or '',
        'charging_power_kw': _kw(d, 'chargingPower'),
        'time_to_target_min': _val(d, 'estimatedChargingTimeToTargetBatteryChargeLevel'),
        'target_level_pct': _val(d, 'targetBatteryChargeLevel'),
        'last_updated': upd or '',
        'last_updated_epoch': to_epoch(upd),
    }
    if loc:
        hl, ho = CONF.get('home_lat'), CONF.get('home_lon')
        dist = round(distance_m(loc['lat'], loc['lon'], hl, ho)) if hl is not None and ho is not None else None
        home = '' if dist is None else (1 if dist <= CONF['home_radius_m'] else 0)
        vals.update({'latitude': round(loc['lat'], 6), 'longitude': round(loc['lon'], 6),
                     'location_updated': loc['updated'], 'distance_home_m': dist, 'at_home': home,
                     'charging_at_home': 1 if vals['charging'] and home == 1 else 0,
                     'plugged_in_at_home': 1 if vals['plugged_in'] and home == 1 else 0})
    for k, v in vals.items():
        msgs.append((f'{t}/{k}', '' if v is None else v))
    return msgs


def poll():
    vin = CONF.get('vin')
    if len(vin or '') != 17:
        raise Unauthorized('VIN not configured (17 characters)')
    return api_get(f'/energy/v2/vehicles/{vin}/state')


def write_state(obj):
    try:
        write_json(STATE, obj, 0o644)
    except Exception as e:
        log(4, f'cannot write state file: {e}')


# ---------------------------------------------------------------- main loop

def mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def stop(*_):
    global RUN
    RUN = False


def main():
    global CONF, ERR_SINCE
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    once = '--once' in sys.argv
    cfg_mtime, tok_mtime, last_err, last_loc_err = 'init', 'init', 'init', ''
    log(6, f'{PLUGIN} {VERSION} started, config {CFG}')
    while RUN:
        m = mtime(CFG)
        if m != cfg_mtime:
            CONF, cfg_mtime = load_conf(), m
            log(6, f'config loaded: interval={CONF["interval"]}s topic={CONF["topic"]} enabled={CONF["enabled"]} '
                   f'vin=…{CONF["vin"][-4:]}')
        tok_mtime = mtime(TOKENS)
        if CONF.get('enabled'):
            try:
                d = poll()
                loc, loc_err = read_location()
                if loc_err and loc_err != last_loc_err:
                    log(4, f'location: {loc_err}')
                last_loc_err = loc_err
                msgs, err = build_messages(d, True, '', loc, loc_err), None
            except Unauthorized as e:
                err = f'unauthorized - {e}'
                msgs = build_messages({}, False, err)
            except Exception as e:
                err = f'{type(e).__name__}: {e}'[:300]
                msgs = build_messages({}, False, err)
            if err:
                if ERR_SINCE is None:
                    ERR_SINCE = time.time()
                msgs = build_messages({}, False, err)  # rebuild with current alert state
            elif ERR_SINCE is not None:
                ERR_SINCE = None
                msgs = build_messages(d, True, '', loc, loc_err)  # recovered: rebuild with alert 0
            try:
                mqtt_publish(msgs)
                mq = 'ok'
            except Exception as e:
                mq = f'{type(e).__name__}: {e}'
                log(3, f'MQTT publish failed: {mq}')
            if err != last_err:
                log(3 if err else 6, err or 'Volvo Energy API read OK')
                last_err = err
            log(7, 'published: ' + ', '.join(f'{k.split("/", 1)[1]}={v}' for k, v in msgs))
            write_state({'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'ok': err is None, 'error': err,
                         'mqtt': mq, 'values': {k.split('/', 1)[1]: v for k, v in msgs}})
            tok_mtime = mtime(TOKENS)  # own refresh is not a reason to poll again
        if once:
            break
        for _ in range(int(CONF['interval'])):
            if not RUN:
                break
            if mtime(CFG) != cfg_mtime or mtime(TOKENS) != tok_mtime:
                break  # new settings or a fresh sign-in: poll right away
            time.sleep(1)
    log(6, f'{PLUGIN} stopped')


if __name__ == '__main__':
    if '--auth-url' in sys.argv:
        cmd_auth_url()
    elif '--exchange' in sys.argv:
        cmd_exchange(sys.stdin.read())
    else:
        main()
