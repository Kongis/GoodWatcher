import sys
import subprocess
import os
import time
import tomllib
import traceback
from good_watcher.db import connection, Guards, Guard, Goods
from good_watcher.notifier import notify_start, notify_error

ODKARLA_URL = "https://live.luigisbox.tech/search?tracker_id=224905-260203&f[]=type:item&f[]=availability:1&q={key}&sort=price_amount:desc&size=48"
SBAZAR_URL = "https://www.sbazar.cz/hledej/{key}"
BAZOS_URL = "https://www.bazos.cz/search.php?hledat={key}"
CYKLOBAZAR_URL = 'https://www.cyklobazar.cz/vsechny-kategorie?q={key}'
AUKRO_URL = 'https://aukro.cz/lp/nejlepsi-{key}'
DEFAULT_WAIT_TIME = 3600
LOG_TAIL = 3500

def crawl(guards):
    print('Crawler start')

    with open("crawler.log", "w") as log:
        result = subprocess.run(
            [sys.executable, "crawler.py"],
            stdout=log, stderr=log,
        )

    if result.returncode == 0:
        print("Crawler was successful")
    else:
        print(f"Crawler failed with code {result.returncode}")
        with open("crawler.log", errors="replace") as log:
            tail = log.read()[-LOG_TAIL:]
        notify_error(f"crawler skončil s kódem {result.returncode}", tail)
        return

    count = guards.conn.execute("SELECT COUNT(*) FROM goods").fetchone()[0]
    print(f'Records in DB: {count}')


def crawler(guards, wait_time):

    while True:
        try:
            crawl(guards)
        except Exception:
            traceback.print_exc()
            notify_error("hlavní smyčka", traceback.format_exc())

        print("WAITING")
        time.sleep(wait_time)


def watcherUrl(w):
    match w['site']:

        case 'odkarla':
            return ODKARLA_URL.format(key=w['search'])
        case 'bazos':
            return BAZOS_URL.format(key=w['search'])
        case 'aukro':
            return AUKRO_URL.format(key=w['search'])
        case 'cyklobazar':
            return CYKLOBAZAR_URL.format(key=w['search'])
        case 'sbazar':
            return SBAZAR_URL.format(key=w['search'])

        case _:
            raise ValueError(f"Invalid site: {w['site']}")


def loadGuard(guards):
    with open("watchers.toml", "rb") as f:
        watchers = tomllib.load(f)

    guards.deactivateAll()
    for w in watchers["watcher"]:
        try:
            newGuard = Guard(w['name'], watcherUrl(w), w['site'], w.get('keywords', ""), True)
            guards.add_shop(newGuard)
        except Exception as e:
            name = w.get('name', '?')
            print(f"Watcher {name} was not load: {e!r}")
            notify_error(f"watcher {name} se nenačetl", repr(e))


def start():
    wait_time = int(os.environ.get("WAIT_TIME") or DEFAULT_WAIT_TIME)
    if wait_time < 0:
        raise ValueError(f"WAIT_TIME must not be negative: {wait_time}")
    guards = Guards(connection(os.environ["DB_PATH"])) #connection("data/app.db")
    Goods(guards.conn)  # vytvoří tabulku, i kdyby první crawl selhal
    loadGuard(guards)
    notify_start(len(guards.active()), wait_time)
    return guards, wait_time


if __name__ == "__main__":
    try:
        guards, wait_time = start()
    except Exception:
        traceback.print_exc()
        notify_error("start aplikace", traceback.format_exc())
        sys.exit(1)

    try:
        crawler(guards, wait_time)
    except KeyboardInterrupt:
        print("GoodWatcher stopped")

    #ONLY FOR DEBUG
    #process = CrawlerProcess(get_project_settings())
    #guard = guards.get("bazos-garmin")
    #process.crawl(guard.spider, guard=guard.name, notify=False, start_url=guard.url)
    #process.start()
    #subprocess.run([sys.executable, "crawler.py", "--first"], check=True)
    #exit(0)