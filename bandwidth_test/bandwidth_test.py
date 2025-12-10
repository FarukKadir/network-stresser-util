import requests
import threading
import time
import math

import random

SERVERS = [
    {"name": "Tele2 (10GB)", "url": "http://speedtest.tele2.net/10GB.zip"},
    {"name": "Tele2 (1GB)", "url": "http://speedtest.tele2.net/1GB.zip"},
    {"name": "Linode (Newark)", "url": "http://speedtest.newark.linode.com/100MB-newark.bin"},
    {"name": "Linode (Frankfurt)", "url": "http://speedtest.frankfurt.linode.com/100MB-frankfurt.bin"},
    {"name": "Linode (Singapore)", "url": "http://speedtest.singapore.linode.com/100MB-singapore.bin"},
    {"name": "Linode (London)", "url": "http://speedtest.london.linode.com/100MB-london.bin"},
    {"name": "Linode (Fremont)", "url": "http://speedtest.fremont.linode.com/100MB-fremont.bin"},
    {"name": "Linode (Dallas)", "url": "http://speedtest.dallas.linode.com/100MB-dallas.bin"},
    {"name": "Linode (Atlanta)", "url": "http://speedtest.atlanta.linode.com/100MB-atlanta.bin"},
    {"name": "Linode (Tokyo)", "url": "http://speedtest.tokyo2.linode.com/100MB-tokyo2.bin"},
    {"name": "Vultr (NJ)", "url": "https://nj-us-ping.vultr.com/vultr.com.1000MB.bin"},
    {"name": "Cloudflare (Global)", "url": "https://speed.cloudflare.com/__down?bytes=104857600"},
    {"name": "Cachefly (Global)", "url": "http://cachefly.cachefly.net/100mb.test"},
    {"name": "Online.net (France)", "url": "http://ping.online.net/100Mo.dat"},
    {"name": "OVH (France)", "url": "http://proof.ovh.net/files/100Mb.dat"},
]

def get_servers():
    return SERVERS

class BandwidthTester:
    def __init__(self, url=None, threads=8):
        self.url = url
        self.threads = threads
        self.running = False
        self.bucket = None
        self.monitor_callback = None
        self.last_speed = 0.0

    def start(self, limit_mbps, callback=None):
        if self.running:
            return
        self.running = True
        self.monitor_callback = callback
        self.limit_bytes_per_sec = (limit_mbps * 1_000_000) / 8
        
        # Start in a separate thread to not block GUI
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.running = False
        if self.bucket:
            self.bucket.stop()

    def _run(self):
        self.bucket = TokenBucket(self.limit_bytes_per_sec)
        
        # Start monitor
        threading.Thread(target=self._monitor, daemon=True).start()

        try:
            resp = requests.head(self.url)
            total_size = int(resp.headers.get("content-length", 0))
            chunk_size = total_size // self.threads if total_size > 0 else 1024*1024*10
            
            while self.running:
                # We restart downloads repeatedly
                threads = []
                for i in range(self.threads):
                    start = i * chunk_size
                    end = start + chunk_size - 1
                    if i == self.threads - 1 and total_size > 0:
                        end = total_size - 1 
                    
                    t = threading.Thread(target=download_chunk, args=(self.url, start, end, self.bucket, i))
                    threads.append(t)
                    t.start()
                
                for t in threads:
                    t.join()
                    if not self.running:
                        break
        except Exception as e:
            print(f"Error: {e}")
        finally:
            self.stop()

    def _monitor(self):
        last_consumed = 0
        while self.running:
            time.sleep(1)
            if not self.bucket: continue
            
            with self.bucket.lock:
                current_consumed = self.bucket.total_consumed
            
            diff = current_consumed - last_consumed
            speed_mbps = (diff * 8) / 1_000_000
            self.last_speed = speed_mbps
            if self.monitor_callback:
                self.monitor_callback(speed_mbps)
            last_consumed = current_consumed

# Re-use existing TokenBucket and download_chunk, just remove main executing code
CHUNK_SIZE = 1024 * 64

class TokenBucket:
    def __init__(self, rate_bytes_per_sec):
        self.rate = rate_bytes_per_sec
        self.capacity = rate_bytes_per_sec 
        self.tokens = self.capacity
        self.last_update = time.time()
        self.lock = threading.Lock()
        self.condition = threading.Condition(self.lock)
        self.running = True
        self.total_consumed = 0

    def consume(self, amount):
        with self.lock:
            while self.running:
                now = time.time()
                elapsed = now - self.last_update
                self.last_update = now
                
                new_tokens = elapsed * self.rate
                self.tokens = min(self.capacity, self.tokens + new_tokens)
                
                if self.tokens >= amount:
                    self.tokens -= amount
                    self.total_consumed += amount
                    return True
                
                needed = amount - self.tokens
                wait_time = needed / self.rate
                self.condition.wait(wait_time)
            return False

    def stop(self):
        with self.lock:
            self.running = False
            self.condition.notify_all()

def download_chunk(url, start, end, bucket, thread_id):
    headers = {"Range": f"bytes={start}-{end}"}
    try:
        with requests.get(url, headers=headers, stream=True, timeout=10) as r:
            r.raise_for_status()
            for chunk in r.iter_content(chunk_size=CHUNK_SIZE):
                if not bucket.running:
                    break
                if chunk:
                    bucket.consume(len(chunk))
    except Exception as e:
        pass

if __name__ == "__main__":
    # Command line usage
    import sys
    limit = 300
    if len(sys.argv) > 1:
        limit = int(sys.argv[1])
    
    print(f"Starting CLI Download Test with {limit} Mbps limit")
    tester = BandwidthTester()
    def print_speed(speed):
        print(f"Speed: {speed:.2f} Mbps")
    
    tester.start(limit, print_speed)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        tester.stop()
