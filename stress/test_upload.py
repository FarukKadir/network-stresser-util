import requests
import time
import threading

CHUNK_SIZE = 1024 * 64

def test_endpoint(url):
    print(f"Testing {url}...")
    try:
        def data_gen():
            total_sent = 0
            target = 5 * 1024 * 1024 # 5 MB test
            while total_sent < target:
                chunk = b'0' * CHUNK_SIZE
                yield chunk
                total_sent += len(chunk)
        
        start = time.time()
        resp = requests.post(url, data=data_gen(), timeout=30)
        end = time.time()
        
        duration = end - start
        speed_mbps = (5 * 8) / duration
        print(f"Success! Status: {resp.status_code}, Duration: {duration:.2f}s, Speed: {speed_mbps:.2f} Mbps")
    except Exception as e:
        print(f"Failed: {e}")

if __name__ == "__main__":
    # Current implementation
    test_endpoint("https://httpbin.org/post")
    
    # Potential better endpoint
    test_endpoint("http://speedtest.tele2.net/upload.php")
    
    # Another common one
    test_endpoint("http://ipv4.ikoula.testdebit.info/")
