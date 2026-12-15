"""Restart failed background workers with bounded backoff and optional alerts."""
import os
import sys
import time
import subprocess
import logging
from urllib.request import urlopen, Request
from urllib.parse import urlencode

def alert(name, code):
    logging.warning("Worker %s exited (%s)",name,code)
    chat=os.getenv("ALERT_CHAT_ID")
    token=os.getenv("BOT_TOKEN")
    if chat and token:
        try:
            with urlopen(Request("https://api.telegram.org/bot"+token+"/sendMessage",
                data=urlencode({"chat_id":chat,"text":f"TG Finder: {name} exited ({code}); restarting"}).encode()),timeout=10) as response:
                response.read(1024)
        except Exception:
            logging.warning("Worker alert delivery failed")

def supervise(command):
    delay=5
    last_alert=float("-inf")
    while True:
        started=time.monotonic()
        try:
            code=subprocess.call(command)
        except OSError:
            code=-1
        now=time.monotonic()
        if now-last_alert>=900:
            alert(os.path.basename(command[1] if len(command)>1 and command[1].endswith(".py") else command[0]),code)
            last_alert=now
        if now-started>300:
            delay=5
        time.sleep(delay)
        delay=min(300,delay*2)

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    if len(sys.argv)<2:
        sys.exit(2)
    supervise(sys.argv[1:])
