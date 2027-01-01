import scrapy
from urllib.parse import urlencode
from scrapy.http import Response
import time

class bazos(scrapy.Spider):
    name = "bazos"

    def __init__(self, guard=None, notify=True, start_url=None, **kwargs):
        super().__init__(**kwargs)
        self.guard = guard 
        self.start_urls = [start_url]
        self.notify = notify

        

    async def start(self):
        yield scrapy.Request(
            url=self.start_urls[0],
            dont_filter=True,
            callback=self.parse,
        )

    def parse(self, response: Response):
        for item in response.xpath('//div[@class="inzeraty inzeratyflex"]'):
            
            title = item.xpath('.//h2[@class="nadpis"]//text()').get()
            url = item.xpath('.//h2[@class="nadpis"]/a/@href').get()
            price = item.xpath('./div[@class="inzeratycena"]//text()').get()
            
            if price is None or title is None or url is None:
                continue
            
            price = "".join(ch for ch in price if ch.isdigit())
            price = "0" if price == "" else price
            price = int(price)

            good = {
                "guard": self.guard,
                "url": response.urljoin(url),
                "title": title,
                "price": price,
                "notify": self.notify
            }

            yield response.follow(
                url,
                callback=self.parse_detail,
                errback=self.detail_failed,
                cb_kwargs={"good": good},
                meta={"handle_httpstatus_list": [404, 410]},
            )

        next_page = response.xpath('//div[@class="strankovani"]/*[last()]/@href').get()

        time.sleep(2)        
        if next_page is not None:
            print('FOLLOW NEXT PAGE')
            print(next_page)
            yield response.follow(next_page, callback=self.parse)

    def parse_detail(self, response: Response, good):
        if response.status != 200:
            self.logger.info(f"Inzerát už neexistuje: {good['url']}")
            return

        text = response.xpath('//div[@class="popisdetail"]//text()').getall()
        yield {**good, "description": "".join(text).strip()}

    def detail_failed(self, failure):
        # Detail se nepodařilo otevřít, inzerát uložíme aspoň s údaji z výpisu
        good = failure.request.cb_kwargs["good"]
        self.logger.error(f"Detail inzerátu se nepodařilo otevřít: {good['url']} ({failure.value!r})")
        yield {**good, "description": ""}
