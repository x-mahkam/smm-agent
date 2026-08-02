#!/usr/bin/env python3
"""Ishga tushirish nuqtasi.

Buyruqlar:
    python main.py init            bazani yaratish
    python main.py run             doimiy ishlash rejimi (asosiy)
    python main.py plan            hozir haftalik reja tuzish
    python main.py queue           navbatni ko'rish
    python main.py attach <id> <fayl>   postga video/rasm biriktirish
    python main.py preview <id>    rasmni sinov uchun chizib ko'rish
    python main.py youtube-auth    YouTube avtorizatsiyasi
"""

import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("smm")


def cmd_run() -> None:
    from apscheduler.schedulers.blocking import BlockingScheduler
    from apscheduler.triggers.cron import CronTrigger

    import approval_bot
    import config
    import db
    import planner
    import publisher

    db.init()
    approval_bot.start_in_background()

    sched = BlockingScheduler(timezone=config.TIMEZONE)

    # Har dushanba 07:00 da yangi haftalik reja
    sched.add_job(
        planner.generate_and_store,
        CronTrigger(day_of_week="mon", hour=7, minute=0),
        id="weekly_plan",
    )
    # Har 10 daqiqada: vaqti yaqinlashgan draftlarni tayyorlab tasdiqqa yuborish
    sched.add_job(approval_bot.prepare_due_drafts, "interval", minutes=10, id="prepare")
    # Har daqiqada: vaqti kelgan tasdiqlangan postlarni joylash
    sched.add_job(publisher.publish_due, "interval", minutes=1, id="publish")

    log.info("Agent ishga tushdi. DRY_RUN=%s", config.DRY_RUN)
    approval_bot._notify_admin("🤖 SMM agent ishga tushdi")

    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("To'xtatildi")


def cmd_init() -> None:
    import db

    db.init()
    print("Baza tayyor.")


def cmd_plan() -> None:
    import db
    import planner

    db.init()
    print(f"{planner.generate_and_store()} ta post rejaga qo'shildi.")


def cmd_queue() -> None:
    import db

    db.init()
    for status in ("draft", "pending", "approved", "published", "failed"):
        posts = db.list_by_status(status, limit=20)
        if not posts:
            continue
        print(f"\n[{status}]")
        for p in posts:
            mark = f" ⚠️ {p['error'][:60]}" if p.get("error") else ""
            print(f"  #{p['id']:<4} {p['platform']:<10} {p['scheduled_at'][:16]}  {p['topic']}{mark}")


def cmd_attach(post_id: str, path: str) -> None:
    import db

    db.init()
    db.update(int(post_id), media_paths=[path])
    print(f"#{post_id} ga {path} biriktirildi.")


def cmd_preview(post_id: str) -> None:
    import db
    import image_maker

    db.init()
    post = db.get_post(int(post_id))
    if not post or not post.get("image_spec"):
        print("Bu postda image_spec yo'q.")
        return
    print("Rasm:", image_maker.render(post["image_spec"]))


def cmd_youtube_auth() -> None:
    from platforms import youtube_pub

    youtube_pub.authorize()


COMMANDS = {
    "run": cmd_run,
    "init": cmd_init,
    "plan": cmd_plan,
    "queue": cmd_queue,
    "attach": cmd_attach,
    "preview": cmd_preview,
    "youtube-auth": cmd_youtube_auth,
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    COMMANDS[sys.argv[1]](*sys.argv[2:])
