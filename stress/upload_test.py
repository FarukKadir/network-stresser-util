import requests
import threading
import time
import os

# Configuration
URL = "http://speedtest.tele2.net/upload.php"
THREADS = 8
# Upload size per request (e.g., 50MB). 
UPLOAD_SIZE_PER_REQUEST = 50 * 1024 * 1024 

class UploadTester:
    def __init__(self, url=URL, threads=8):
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
        
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.running = False
        if self.bucket:
            self.bucket.stop()

    def _run(self):
        self.bucket = TokenBucket(self.limit_bytes_per_sec)
        threading.Thread(target=self._monitor, daemon=True).start()

        threads = []
        try:
            for i in range(self.threads):
                t = threading.Thread(target=upload_worker, args=(self.url, self.bucket, i))
                threads.append(t)
                t.start()
            
            for t in threads:
                t.join()
        except Exception:
            pass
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

def limited_generator(bucket, total_size):
    """Yields chunks of data, respecting the rate limit."""
    generated = 0
    random_chunk = os.urandom(1024 * 64)
    CHUNK_SIZE = 1024 * 64
    
    while generated < total_size and bucket.running:
        to_send = min(CHUNK_SIZE, total_size - generated)
        
        if bucket.consume(to_send):
            yield random_chunk[:to_send]
            generated += to_send
        else:
            break

def upload_worker(url, bucket, thread_id):
    while bucket.running:
        try:
            gen = limited_generator(bucket, UPLOAD_SIZE_PER_REQUEST)
            resp = requests.post(url, data=gen, stream=True, timeout=60)
            resp.content 
        except Exception as e:
            if bucket.running:
                time.sleep(1)

if __name__ == "__main__":
    import sys
    limit = 150
    if len(sys.argv) > 1:
        limit = int(sys.argv[1])
    
    print(f"Starting CLI Upload Test with {limit} Mbps limit")
    tester = UploadTester()
    def print_speed(speed):
        print(f"Speed: {speed:.2f} Mbps")
    
    tester.start(limit, print_speed)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        tester.stop()
