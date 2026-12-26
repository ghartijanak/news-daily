"""Phase 6 — run the briefing automatically every morning.

    python scheduler.py               # every day at 06:30 local time
    BRIEFING_TIME=07:15 python scheduler.py
    python scheduler.py --now         # also build one immediately
"""
import logging
import os
import sys

from apscheduler.schedulers.blocking import BlockingScheduler

from newsagent import pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
hour, minute = (int(x) for x in os.getenv("BRIEFING_TIME", "06:30").split(":"))


def job():
    try:
        bid = pipeline.run()
        logging.info("Briefing #%s ready", bid)
    except Exception:
        logging.exception("Briefing run failed")


if __name__ == "__main__":
    if "--now" in sys.argv:
        job()
    sched = BlockingScheduler()
    sched.add_job(job, "cron", hour=hour, minute=minute, misfire_grace_time=3600, coalesce=True)
    logging.info("Scheduled daily briefing at %02d:%02d. Ctrl+C to stop.", hour, minute)
    sched.start()
