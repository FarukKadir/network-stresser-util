import requests
import time

SERVERS = [
    # Current list to test
    {"name": "Tele2 (10GB)", "url": "http://speedtest.tele2.net/10GB.zip"},
    {"name": "Linode (Newark)", "url": "http://speedtest.newark.linode.com/100MB-newark.bin"},
    {"name": "Linode (Frankfurt)", "url": "http://speedtest.frankfurt.linode.com/100MB-frankfurt.bin"},
    {"name": "Linode (Singapore)", "url": "http://speedtest.singapore.linode.com/100MB-singapore.bin"},
    {"name": "Vultr (NJ)", "url": "https://nj-us-ping.vultr.com/vultr.com.1000MB.bin"},
    {"name": "Hetzner (Germany)", "url": "https://speed.hetzner.de/100MB.bin"},
    {"name": "Cloudflare (Global)", "url": "https://speed.cloudflare.com/__down?bytes=104857600"},
    {"name": "Azure (US East)", "url": "https://speedtest.azurewebsites.net/100mb.bin"},
    {"name": "GCP (US Central)", "url": "https://storage.googleapis.com/cloud-training/archinfra/100mb.bin"},
    
    # Candidates (Expanded Reliable List)
    {"name": "Linode (London)", "url": "http://speedtest.london.linode.com/100MB-london.bin"},
    {"name": "Linode (Fremont)", "url": "http://speedtest.fremont.linode.com/100MB-fremont.bin"},
    {"name": "Linode (Dallas)", "url": "http://speedtest.dallas.linode.com/100MB-dallas.bin"},
    {"name": "Linode (Atlanta)", "url": "http://speedtest.atlanta.linode.com/100MB-atlanta.bin"},
    {"name": "Linode (Tokyo)", "url": "http://speedtest.tokyo2.linode.com/100MB-tokyo2.bin"},
    {"name": "Tele2 (1GB)", "url": "http://speedtest.tele2.net/1GB.zip"},
    {"name": "Tele2 (100MB)", "url": "http://speedtest.tele2.net/100MB.zip"},
    {"name": "Cachefly (Global)", "url": "http://cachefly.cachefly.net/100mb.test"},
    {"name": "Online.net (France)", "url": "http://ping.online.net/100Mo.dat"},
    {"name": "OVH (Roubaix)", "url": "http://proof.ovh.net/files/100Mb.dat"},
]

def test_servers():
    print(f"{'Server Name':<30} | {'Status':<10} | {'Time (s)':<10} | {'Size'}")
    print("-" * 70)
    for server in SERVERS:
        try:
            start = time.time()
            # Use stream=True to avoid downloading the whole file, just check headers/start
            with requests.get(server['url'], stream=True, timeout=5) as r:
                duration = time.time() - start
                size = r.headers.get('content-length', 'Unknown')
                status = "OK" if r.ok else f"ERR {r.status_code}"
                print(f"{server['name']:<30} | {status:<10} | {duration:<10.2f} | {size}")
        except Exception as e:
            print(f"{server['name']:<30} | FAIL       | -          | {str(e)[:20]}")

if __name__ == "__main__":
    test_servers()
