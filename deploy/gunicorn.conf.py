# One worker owns the physical panel. Threads handle concurrent web requests.
workers = 1
threads = 4
worker_class = "gthread"
forwarded_allow_ips = ""


def post_worker_init(worker):
    from app import start_workers

    start_workers()
