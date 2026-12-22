"""Render public profile data. Persist only the latest day and count per streak."""
import datetime as dt
import json, os, re, base64, time, hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from http.client import IncompleteRead
from xml.etree import ElementTree as ET
from html import escape

out = Path('cards')
out.mkdir(exist_ok=True)
today = dt.datetime.now(dt.timezone.utc).date()
day = dt.timedelta(days=1)
file = out / 'days.json'
state = json.loads(file.read_text()) if file.exists() else {}

def get(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent':'Mozilla/5.0'}), timeout=18) as res:
                return res.read().decode()
        except (IncompleteRead, TimeoutError, OSError):
            if attempt == 2: raise
            time.sleep(1)

def observe(key, date):
    last, count = state.get(key, ['', 0])
    if date.isoformat() > last:
        state[key] = [date.isoformat(), count + 1 if last == (date-day).isoformat() else 1]

def streak(key):
    if key not in state:
        return '—'
    last, count = state[key]
    return count if dt.date.fromisoformat(last) >= today-day else 0

def active_today(key):
    return key in state and state[key][0] == today.isoformat()

font = base64.b64encode((Path(__file__).parent/'fonts/LibreCaslonDisplay-Regular.ttf').read_bytes()).decode()
def save(name, content, h=64):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="840" height="{h}" viewBox="0 0 840 {h}"><style>@font-face{{font-family:Caslon;src:url(data:font/ttf;base64,{font}) format("truetype")}}</style><rect width="840" height="{h}" fill="#160f0b"/><g font-family="Caslon,Georgia,serif" text-anchor="middle">{content}</g></svg>'
    ET.fromstring(svg)
    (out / (name+'.svg')).write_text(svg, encoding='utf8')

def streak_counter(x, value, active):
    flame_color = '#ff9d32' if active else '#a7a7a7'
    return (
        f'<text x="{x}" y="52" font-size="19" fill="{flame_color}">🔥'
        f'<tspan dx="5" font-size="22" fill="#ffffff">{escape(str(value))}</tspan></text>'
    )

def label(x,y,value,size,color='#faecd6'):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(str(value))}</text>'

def short(s):
    return s if len(s)<=21 else s[:20]+'…'

dividers = '<path stroke="#957458" d="M280 10v44 M560 10v44"/>'
uid = os.getenv('DISCORD_ID','')
def artwork(activity):
    app = str(activity.get('application_id',''))
    assets = activity.get('assets') or {}
    key = str(activity.get('large_image') or assets.get('large_image') or '')
    if key.startswith('mp:'):
        url = 'https://media.discordapp.net/' + key[3:]
    elif app.isdecimal() and key.isdecimal():
        url = f'https://cdn.discordapp.com/app-assets/{app}/{key}.png?size=512'
    else:
        return ''
    try:
        request = Request(url, headers={'User-Agent':'Mozilla/5.0'})
        with urlopen(request, timeout=8) as response:
            data = response.read(1000001)
            mime = response.headers.get_content_type()
        if len(data)>1000000 or mime not in ('image/png','image/jpeg','image/webp'):
            return ''
        return f'data:{mime};base64,'+base64.b64encode(data).decode()
    except Exception as error:
        print('Game artwork unavailable:',type(error).__name__)
        return ''
def matrix():
    rain = '<rect width="280" height="64" fill="#03130d"/><g font-family="monospace" font-size="10">'
    for i in range(25):
        rain += f'<g transform="translate({8+11*i} 0)"><animateTransform attributeName="transform" type="translate" values="{8+11*i} -12;{8+11*i} 84" dur="{3+(i*7%11)/4}s" begin="-{i*.73}s" repeatCount="indefinite"/>'
        for j in range(-9,8):
            v=j%8
            rain += f'<text y="{j*12}" fill="{("#9fffc9" if v==7 else "#48e98e")}" opacity="{.09+v*.071}">{"01ABCDEF"[(i*3+j*5+i*j)%8]}</text>'
        rain+='</g>'
    return rain+'</g>'

def background(x,uri):
    if not uri: return ''
    return f'<image x="{x}" width="280" height="64" preserveAspectRatio="xMidYMid slice" href="{uri}" opacity=".46"/>'
current_game_active = False
last_game = state.get('last_game')
if uid.isdecimal():
    try:
        payload = json.loads(get('https://api.lanyard.rest/v1/users/'+uid))
        if not payload.get('success') or not isinstance(payload.get('data'),dict):
            raise RuntimeError('Lanyard did not return a presence object')
        presence = payload['data']
        activities = presence.get('activities') or []
        game_activities = [
            a for a in activities
            if a.get('type') == 0 and a.get('name')
        ]
        ignored_apps = re.compile(
            r'\b(open\s?code|visual studio code|vs code|vscode|cursor|intellij(?: idea)?|'
            r'pycharm|webstorm|rider|clion|sublime text|photoshop|illustrator|blender|'
            r'figma|android studio|xcode|eclipse|visual studio|windows terminal|terminal|'
            r'powershell|command prompt|notepad\+\+|obs(?: studio)?|chrome|firefox|'
            r'microsoft edge)\b',
            re.I
        )
        eligible_games = [
            a for a in game_activities
            if not ignored_apps.search(str(a.get('name','')))
        ]
        print(
            'Lanyard presence OK; '
            f"status={presence.get('discord_status','unknown')}; "
            f"desktop={bool(presence.get('active_on_discord_desktop'))}; "
            f"activities={len(activities)}; "
            f"game_activities={len(game_activities)}; "
            f"eligible_games={len(eligible_games)}"
        )
        activity = eligible_games[0] if eligible_games else None
        if activity:
            start_time = (activity.get('timestamps') or {}).get('start')
            last_game = {
                'name': str(activity.get('name','')),
                'details': str(activity.get('details') or ''),
                'state': str(activity.get('state') or ''),
                'application_id': str(activity.get('application_id') or ''),
                'large_image': str((activity.get('assets') or {}).get('large_image') or ''),
                'started_at': start_time if isinstance(start_time,(int,float)) else None,
                'seen_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes')
            }
            state['last_game'] = last_game
            observe('games',today)
            current_game_active = True
        else:
            print('No eligible game was present in this Lanyard snapshot; saved last game remains unchanged.')
    except Exception as error:
        print('Presence unavailable:',type(error).__name__,str(error)[:160])
def publish_music():
    src = (out/'tracks.txt').read_text('utf8') if (out/'tracks.txt').exists() else ''
    for lang in ['ru','en']:
        save('music-'+lang, src, 64)

def publish_gaming():
    game = last_game or {}
    art = artwork(game) if game else ''
    name = game.get('name','')
    details = ' · '.join(part for part in (game.get('details',''),game.get('state','')) if part)

    if current_game_active:
        start = game.get('started_at')
        if start:
            minutes = max(0,int((time.time()-start/1000)/60))
            duration = f'{minutes//60}:{minutes%60:02d}'
            details = (details+' · ' if details else '') + duration
    elif game:
        seen = game.get('seen_at')
        if seen:
            try:
                stamp = dt.datetime.fromisoformat(seen).astimezone(dt.timezone.utc)
                details = (details+' · ' if details else '') + stamp.strftime('%d %b %Y · %H:%M UTC')
            except ValueError:
                pass
    else:
        details = ''

    if len(details)>92:
        details = details[:89]+'…'

    for lang in ['ru','en']:
        if current_game_active:
            heading = 'СЕЙЧАС ИГРАЕТ' if lang == 'ru' else 'NOW PLAYING'
        else:
            heading = 'ПОСЛЕДНЯЯ ИГРА' if lang == 'ru' else 'LAST PLAYED'

        display_name = name or ('Пока нет данных об игре' if lang == 'ru' else 'No game activity recorded yet')
        display_details = details or (
            'Запусти игру с включённой активностью Discord' if lang == 'ru'
            else 'Start a game with Discord activity sharing enabled'
        )

        content = ''
        if art:
            content += f'<image x="0" y="0" width="840" height="96" preserveAspectRatio="xMidYMid slice" href="{art}" opacity=".42"/>'
        content += '<rect width="840" height="96" fill="#160f0b" opacity=".64"/>'
        content += label(420,25,heading,15,'#d7bda4')
        content += label(420,59,display_name[:56],27,'#fffaf0')
        content += label(420,83,display_details,14,'#f4dbc3')
        save('gaming-'+lang,content,96)

try:
    root = ET.fromstring(get('https://lastfm-recently-played.jeffreyca.workers.dev/svg?user=notsons&count=3&header=0&footer=off&profile=off&logo=0'))
    rows = []
    for link in root.findall('.//{*}a'):
        titles = [e.text for e in link.findall('.//{*}title') if e.text and '\nby ' in e.text]
        if titles:
            track, artist = titles[0].split('\nby ',1)
            rows.append((track,artist.split('\n')[0]))
    assert len(rows)==3
    content = ''
    for image in root.findall('.//{*}image'):
        href = image.get('href','')
        i = int(float(image.get('y','0'))//56)
        if i<3 and re.fullmatch(r'data:image/(?:jpeg|jpg|webp|png);base64,[a-zA-Z0-9+/=]+',href):
            content += f'<image x="{280*i}" width="280" height="64" preserveAspectRatio="xMidYMid slice" href="{href}" opacity=".46"/>'
    content += '<rect width="840" height="64" fill="#110a05" opacity=".28"/>'+dividers
    content += ''.join(label(140+i*280,26,short(t),21,'#fffaf0')+label(140+i*280,50,short(a),17,'#f4dbc3') for i,(t,a) in enumerate(rows))
    (out/'tracks.txt').write_text(content,'utf8')
    dates = set()
    for text in root.itertext():
        for date in re.findall(r'Scrobbled (\w+ \d+, \d{4}) at',text):
            dates.add(dt.datetime.strptime(date,'%b %d, %Y').date())
    for date in sorted(dates):
        observe('music',date)
except Exception as error:
    print('Last.fm unavailable:',type(error).__name__)
    if not (out/'tracks.txt').exists():
        (out/'tracks.txt').write_text(dividers,'utf8')
publish_music()

# Change the README image URL only when the rendered music card changes.
# This gives GitHub Camo a fresh cache key without creating commits every 5 minutes.
music_version = hashlib.sha256((out/'tracks.txt').read_bytes()).hexdigest()[:12]
readme_path = Path('README.md')
if readme_path.exists():
    readme = readme_path.read_text('utf8')
    updated = re.sub(
        r'(https://notsons-git\\.github\\.io/notsons-git/music-(?:ru|en)\\.svg)(?:\\?v=[^"\\s]*)?',
        lambda match: f'{match.group(1)}?v={music_version}',
        readme
    )
    if updated != readme:
        readme_path.write_text(updated, encoding='utf8')
        print(f'Music card cache key updated: {music_version}')

code = '—'
try:
    graph = get('https://github.com/users/notsons-git/contributions')
    cells = dict(re.findall(r'data-date="([\d-]+)"[^>]*data-level="(\d)"',graph))
    if (today-day).isoformat() in cells:
        date = today if int(cells.get(str(today),0)) else today-day
        code = 0
        while int(cells.get(str(date),0)):
            code += 1
            date -= day
except Exception as error:
    print('GitHub unavailable:',type(error).__name__)

file.write_text(json.dumps(state,sort_keys=True))
cover = re.search(r'<image x="0" [^>]*href="(data:image/[^\"]+)"', (out/'tracks.txt').read_text('utf8'))
game_art = artwork(last_game) if last_game else ''
backdrop = matrix()+background(280,game_art)+background(560,cover[1] if cover else '')
backdrop += '<rect width="840" height="64" fill="#0e0906" opacity=".32"/>'
publish_gaming()

for lang,labels in [('ru',['Разработка','Игры','Музыка']),('en',['Development','Gaming','Music'])]:
    content = backdrop+dividers
    counts=[code,streak('games') if uid else '—',streak('music')]
    for i,(title,count) in enumerate(zip(labels,counts)):
        cx = i*280+140
        count_text = str(count)+(' дн.' if lang=='ru' else ' d') if count!='—' else count
        content += label(cx,25,title,19,'#ffffff')
        active = (bool(code and code != '—') if i == 0 else active_today(['games', 'music'][i-1]))
        content += streak_counter(cx, count_text, active)
    save(lang,content)

