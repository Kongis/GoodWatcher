import logging
import os
import sys
import traceback

from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from good_watcher.db import connection, Guards
from good_watcher.notifier import notify_error

IGNORED_STATUS = "httperror/response_ignored_status_count/"


class ErrorCollector(logging.Handler):
    """Sbírá chyby z celého crawlu, aby odešly v jedné souhrnné zprávě."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.errors = {}

    def add(self, guard, key, text, count=1):
        entry = self.errors.setdefault((guard, key), [text, 0])
        entry[1] += count

    def add_exception(self, guard, exc, message):
        key = f"{type(exc).__name__}: {exc}"[:300]
        frames = traceback.extract_tb(exc.__traceback__)
        if frames:
            key += f" ({os.path.basename(frames[-1].filename)}:{frames[-1].lineno})"
        self.add(guard, key, f"{key}\n  {message}")

    def crawl_failed(self, failure, guard):
        """Spider vůbec nenaběhl (chyba v __init__, open_spider apod.)."""
        print(failure.getTraceback(), file=sys.stderr)
        self.add_exception(guard, failure.value, "Spider failed to start")

    def emit(self, record):
        try:
            guard = getattr(getattr(record, "spider", None), "guard", None) or "obecné"
            message = record.getMessage()[:300]
            if record.exc_info and record.exc_info[1]:
                self.add_exception(guard, record.exc_info[1], message)
            else:
                self.add(guard, message, message)
        except Exception:
            self.handleError(record)

    def report(self):
        if not self.errors:
            return
        total = sum(count for _, count in self.errors.values())
        lines = [f"[{guard}] {count}× {text}" for (guard, _), (text, count) in self.errors.items()]
        notify_error(f"crawl ({total}×)", "\n".join(lines))


def main():
    conn = connection("data/app.db")
    guards = Guards(conn)
    process = CrawlerProcess(get_project_settings())

    collector = ErrorCollector()
    logging.getLogger().addHandler(collector)
    crawlers = []

    try:
        for g in guards.active():
            crawler = process.create_crawler(g.spider)
            crawlers.append((g.name, crawler))
            crawl = process.crawl(crawler, guard=g.name, notify=not g.first, start_url=g.url, keywords=g.keyword)
            crawl.addErrback(collector.crawl_failed, g.name)

        process.start()
        guards.firstRun()
        print("firstRun called")
    finally:
        logging.getLogger().removeHandler(collector)
        # Odpovědi jako 403 nebo 404 Scrapy loguje jen jako INFO
        for name, crawler in crawlers:
            try:
                stats = crawler.stats.get_stats()
            except (AttributeError, RuntimeError):
                continue    # spider nenaběhl, statistiky nemá
            for key, count in stats.items():
                if key.startswith(IGNORED_STATUS):
                    text = f"HTTP {key.removeprefix(IGNORED_STATUS)}"
                    collector.add(name, text, text, count)
        collector.report()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Pád ohlásí run.py podle návratového kódu a konce logu
        sys.stdout.flush()
        traceback.print_exc()
        sys.exit(1)
