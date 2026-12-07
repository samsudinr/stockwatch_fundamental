import logging, os, time
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from . import config, db, pipeline, news, digest, events

logging.basicConfig(level=logging.INFO)

def each(fn):
    for st in config.load()["stocks"]:
        try: fn(st["ticker"])
        except news.QuotaHabis:
            logging.error("Kuota OpenAI habis, %s dihentikan", fn.__name__); return
        except Exception: logging.exception("%s gagal untuk %s", fn.__name__, st["ticker"])
        time.sleep(1)

def full_all(): each(pipeline.full_refresh)
def news_all(): each(news.refresh_news)
def owners_all(): each(news.refresh_owners)

def _hm(env, default):
    h, m = os.getenv(env, default).split(":")
    return int(h), int(m)

if __name__ == "__main__":
    db.init()
    full_all()
    sch = BlockingScheduler()
    sch.add_job(pipeline.refresh_prices, "interval", seconds=int(os.getenv("PRICE_INTERVAL", 60)))
    sch.add_job(full_all, "interval", hours=12)
    now = datetime.now().astimezone()
    sch.add_job(news_all, "interval", hours=2, next_run_time=now)
    sch.add_job(owners_all, "interval", days=7, next_run_time=now)

    sch.add_job(events.refresh, "interval", hours=12, next_run_time=now)

    h, m = _hm("DIGEST_ID_TIME", "16:45")
    sch.add_job(lambda: digest.run("ID"), CronTrigger(day_of_week="mon-fri", hour=h, minute=m, timezone="Asia/Jakarta"), id="digest_id", misfire_grace_time=1800)
    h, m = _hm("DIGEST_US_TIME", "06:00")
    sch.add_job(lambda: digest.run("US"), CronTrigger(day_of_week="tue-sat", hour=h, minute=m, timezone="Asia/Jakarta"), id="digest_us", misfire_grace_time=1800)
    sch.start()

# if __name__ == "__main__":
#     db.init()
#     full_all()
#     sch = BlockingScheduler()
#     sch.add_job(pipeline.refresh_prices, "interval", seconds=int(os.getenv("PRICE_INTERVAL", 60)))
#     sch.add_job(full_all, "interval", hours=12)
#     now = datetime.now().astimezone()
#     sch.add_job(news_all, "interval", hours=2, next_run_time=now)
#     sch.add_job(owners_all, "interval", days=7, next_run_time=now)
#     sch.start()