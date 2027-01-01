from good_watcher.db import connection, Goods
from good_watcher.notifier import send
from scrapy.exceptions import DropItem
import time
import unicodedata
# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface

COLOR_NEW = 0x2ECC71        # zelená
COLOR_DROP = 0x2ECC71       # zelená: cena klesla
COLOR_RISE = 0xE74C3C       # červená: cena stoupla

def fmt_price(value: float) -> str:
    return f"{value:,.0f}".replace(",", "\u00a0") + "\u00a0Kč"

def normalize(text: str) -> str:
    """Odstraní diakritiku a převede na malá písmena."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()

def matches(item, keywords) -> bool:
    """Název a popis musí dohromady obsahovat všechna slova z keywords."""
    text = normalize(f"{item['title']} {item.get('description', '')}")
    return all(word in text for word in normalize(keywords or "").split())

def notify(type, item, old_price=0):
    match type:
        case 0: #New product

            embed = {
                "title": f"🆕 {item['title']}"[:256],
                "url": item["url"],
                "description": f"Nové zboží za **{fmt_price(item['price'])}**",
                "color": COLOR_NEW,
                "fields": [
                    {"name": "Cena", "value": fmt_price(item["price"]), "inline": True},
                    {"name": "Watcher", "value": item['guard'], "inline": True},
                ],
            }

        case 1: #Price change
            new_price: float = item["price"]
            diff = new_price - old_price
            percent = diff / old_price * 100 if old_price else 0
            dropped = diff < 0

            arrow = "📉" if dropped else "📈"
            sign = "" if dropped else "+"

            embed = {
                "title": f"{arrow} {item['title']}"[:256],
                "url": item["url"],
                "description": f"~~{fmt_price(old_price)}~~ → **{fmt_price(new_price)}**",
                "color": COLOR_DROP if dropped else COLOR_RISE,
                "fields": [
                    {"name": "Původní cena", "value": fmt_price(old_price), "inline": True},
                    {"name": "Nová cena", "value": fmt_price(new_price), "inline": True},
                    {
                        "name": "Změna",
                        "value": f"{sign}{fmt_price(diff)} ({sign}{percent:.1f} %)",
                        "inline": True,
                    },
                    {"name": "Watcher", "value": item['guard'], "inline": False},
                ],
            }

    send(embed)
    time.sleep(5)

class GoodWatcherPipeline:
    def open_spider(self, spider):
        self.conn = connection("data/app.db")
        self.products = Goods(self.conn)

    def close_spider(self, spider):
        self.conn.close()

    def process_item(self, item, spider):
        if not matches(item, spider.keywords):
            raise DropItem("Neodpovídá keywords", log_level="DEBUG")

        result = self.products.upsert(item)
        if result is None:
            return
        
        if result == -1:
            spider.logger.info(f"Nové zboží: {item['title']}")
            if item['notify']:
                notify(0, item)
        else:
            spider.logger.info(f"Změna ceny: {item['title']} -> {item['price']}")
            if item['notify']:
                notify(1, item, result)

