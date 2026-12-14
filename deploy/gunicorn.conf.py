# One worker owns the physical panel. Threads handle concurrent web requests.
workers = 1
threads = 4
worker_class = "gthread"
certfile = "/etc/home-calendar/calendar.crt"
keyfile = "/etc/home-calendar/calendar.key"
forwarded_allow_ips = ""


def post_worker_init(worker):
    from app import start_workers

    start_workers()
