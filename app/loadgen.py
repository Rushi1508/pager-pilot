import os, time, urllib.request
URL = os.getenv("TARGET", "http://web:8080/"); RPS = float(os.getenv("RPS", "5"))
while True:
    try: urllib.request.urlopen(URL, timeout=3).read()
    except Exception: pass
    time.sleep(1 / RPS)
