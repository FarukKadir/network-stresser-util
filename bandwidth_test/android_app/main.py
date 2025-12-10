import flet as ft
import requests
import threading
import time
import math

# Verified Server List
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

CHUNK_SIZE = 1024 * 64
NUM_THREADS = 4

# --- Logic Classes (Reuse) ---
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
                if wait_time > 1.0: wait_time = 1.0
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
                if not bucket.running: break
                if chunk: bucket.consume(len(chunk))
    except Exception: pass

def upload_worker(url, bucket, thread_id):
    try:
        def data_gen():
            chunk = b'0' * CHUNK_SIZE
            total_sent = 0
            target = 50 * 1024 * 1024 # Increased to 50MB
            while total_sent < target and bucket.running:
                bucket.consume(len(chunk))
                yield chunk
                total_sent += len(chunk)
        
        requests.post(url, data=data_gen(), timeout=30)
    except Exception as e:
        print(f"UL Thread {thread_id} Error: {e}")

class BandwidthTester:
    def __init__(self):
        self.running = False
        self.bucket = None
        self.threads = NUM_THREADS

    def run_download_once(self, url, limit_mbps, on_progress):
        self.running = True
        limit_bytes = (limit_mbps * 1_000_000) / 8
        self.bucket = TokenBucket(limit_bytes)
        
        threading.Thread(target=self._monitor, args=(on_progress,), daemon=True).start()

        try:
            resp = requests.head(url, timeout=5)
            total_size = int(resp.headers.get("content-length", 0))
            if total_size == 0: total_size = 100 * 1024 * 1024 

            chunk_size = total_size // self.threads
            threads = []
            for i in range(self.threads):
                start = i * chunk_size
                end = start + chunk_size - 1
                if i == self.threads - 1: end = total_size - 1 
                t = threading.Thread(target=download_chunk, args=(url, start, end, self.bucket, i))
                threads.append(t)
                t.start()
            for t in threads: t.join()
        except Exception as e: print(f"DL Error: {e}")
        finally:
            if self.bucket: self.bucket.stop()
            self.running = False

    def run_upload_once(self, limit_mbps, on_progress):
        self.running = True
        limit_bytes = (limit_mbps * 1_000_000) / 8
        self.bucket = TokenBucket(limit_bytes)
        
        threading.Thread(target=self._monitor, args=(on_progress,), daemon=True).start()
        
        try:
            url = "http://speedtest.tele2.net/upload.php"
            threads = []
            for i in range(self.threads):
                t = threading.Thread(target=upload_worker, args=(url, self.bucket, i))
                threads.append(t)
                t.start()
            
            for t in threads: t.join()
                
        except Exception as e: print(f"UL Error: {e}")
        finally:
             if self.bucket: self.bucket.stop()
        self.running = False

    def _monitor(self, callback):
        last_consumed = 0
        while self.running and self.bucket and self.bucket.running:
            time.sleep(1)
            with self.bucket.lock: current = self.bucket.total_consumed
            diff = current - last_consumed
            speed = (diff * 8) / 1_000_000
            callback(speed)
            last_consumed = current
    
    def stop(self):
        self.running = False
        if self.bucket: self.bucket.stop()

# --- Main App ---
def main(page: ft.Page):
    page.title = "Wow Stresser"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 0
    page.bgcolor = "#121212" # Dark Background
    page.fonts = {
        "Inter": "https://raw.githubusercontent.com/google/fonts/master/ofl/inter/Inter-Bold.ttf"
    }

    dl_tester = BandwidthTester()
    ul_tester = BandwidthTester()
    stop_event = threading.Event()

    # --- Colors & Styles ---
    COLOR_RED = "#E50914" 
    COLOR_GREY = "#4A4A4A" 
    COLOR_BG_CARD = "#1c1c1e"
    COLOR_TEXT = "#FFFFFF"
    
    # --- State ---
    # dl_data and ul_data removed

    # --- Central Gauge ---
    dl_speed_text = ft.Text("0.00", size=40, weight=ft.FontWeight.W_900, color=COLOR_RED, font_family="Inter")
    ul_speed_text = ft.Text("0.00", size=24, weight=ft.FontWeight.BOLD, color="grey", font_family="Inter")
    
    # Outer Ring = Download (Red)
    dl_ring = ft.ProgressRing(
        width=250, height=250, stroke_width=20, 
        value=0, color=COLOR_RED, bgcolor="#2c2c2e"
    )
    
    # Inner Ring = Upload (Grey)
    ul_ring = ft.ProgressRing(
        width=180, height=180, stroke_width=15, 
        value=0, color=COLOR_GREY, bgcolor="#2c2c2e"
    )

    gauge_stack = ft.Stack(
        [
            ft.Container(content=dl_ring, alignment=ft.alignment.center, width=250, height=250),
            ft.Container(content=ul_ring, alignment=ft.alignment.center, width=250, height=250),
            ft.Container(
                content=ft.Column([
                    ft.Row([ft.Icon(ft.Icons.DOWNLOAD_ROUNDED, color=COLOR_RED, size=16), dl_speed_text], alignment=ft.MainAxisAlignment.CENTER, spacing=5),
                    ft.Row([ft.Icon(ft.Icons.UPLOAD_ROUNDED, color="grey", size=14), ul_speed_text], alignment=ft.MainAxisAlignment.CENTER, spacing=5),
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=5),
                alignment=ft.alignment.center, width=250, height=250
            )
        ],
        width=250, height=250
    )

    # --- Navigation Drawer Controls ---
    mode_selector = ft.SegmentedButton(
        allow_multiple_selection=True,
        selected={"download"},
        style=ft.ButtonStyle(
            color={"selected": "white", "": "grey"},
            bgcolor={"selected": COLOR_RED, "": "#2c2c2e"},
            side={"selected": ft.BorderSide(0, "transparent"), "": ft.BorderSide(0, "transparent")} 
        ),
        segments=[
            ft.Segment(value="download", label=ft.Text("Download"), icon=ft.Icon(ft.Icons.DOWNLOAD_ROUNDED)),
            ft.Segment(value="upload", label=ft.Text("Upload"), icon=ft.Icon(ft.Icons.UPLOAD_ROUNDED)),
        ],
    )

    server_dropdown = ft.Dropdown(
        label="Select Server",
        options=[ft.dropdown.Option(s['name']) for s in SERVERS],
        value=SERVERS[0]['name'],
        border_radius=10,
        filled=True,
        bgcolor="#2c2c2e",
        border_color="transparent",
        color="white",
        text_size=14,
    )

    dl_slider = ft.Slider(min=1, max=1000, divisions=100, value=100, active_color=COLOR_RED, thumb_color="white")
    dl_limit_label = ft.Text("DL Limit: 100 Mbps", color=COLOR_RED, weight=ft.FontWeight.BOLD)
    
    ul_slider = ft.Slider(min=1, max=1000, divisions=100, value=50, active_color=COLOR_GREY, thumb_color="white")
    ul_limit_label = ft.Text("UL Limit: 50 Mbps", color=COLOR_GREY, weight=ft.FontWeight.BOLD)

    def on_dl_change(e):
        dl_limit_label.value = f"DL Limit: {int(e.control.value)} Mbps"
        page.update()
    dl_slider.on_change = on_dl_change

    def on_ul_change(e):
        ul_limit_label.value = f"UL Limit: {int(e.control.value)} Mbps"
        page.update()
    ul_slider.on_change = on_ul_change

    continuous_switch = ft.Switch(label="Continuous Loop", value=True, active_color=COLOR_RED)

    # Define Drawer (Assign to page)
    drawer = ft.NavigationDrawer(
        bgcolor="#1c1c1e",
        controls=[
            ft.Container(height=20),
            ft.Container(
                content=ft.Text("Settings", size=20, weight=ft.FontWeight.BOLD, color="white"),
                padding=ft.padding.only(left=20, bottom=10)
            ),
            ft.Divider(color="#2c2c2e"),
            ft.Container(
                content=ft.Column([
                    ft.Text("Testing Mode", size=14, color="grey", weight=ft.FontWeight.BOLD),
                    mode_selector,
                    ft.Container(height=20),
                    
                    ft.Text("Server", size=14, color="grey", weight=ft.FontWeight.BOLD),
                    server_dropdown,
                    ft.Container(height=20),
                    
                    dl_limit_label,
                    dl_slider,
                    
                    ul_limit_label,
                    ul_slider,
                    
                    ft.Divider(color="#2c2c2e"),
                    continuous_switch,
                ]),
                padding=20
            )
        ]
    )
    page.drawer = drawer

    def show_drawer(e):
        drawer.open = True
        page.update()

    # --- Start Button (Gradient) ---
    btn_text = ft.Text("START STRESS", size=18, weight=ft.FontWeight.BOLD, color="white")
    btn_icon = ft.Icon(ft.Icons.BOLT_ROUNDED, color="white", size=28)
    
    start_container = ft.Container(
        content=ft.Row([btn_icon, btn_text], alignment=ft.MainAxisAlignment.CENTER),
        gradient=ft.LinearGradient(
            begin=ft.alignment.top_left,
            end=ft.alignment.bottom_right,
            colors=[COLOR_RED, "#8b0000"] # Red to Dark Red
        ),
        padding=20,
        border_radius=30,
        shadow=ft.BoxShadow(spread_radius=1, blur_radius=15, color="#66E50914", offset=ft.Offset(0, 5)),
        on_click=lambda e: on_start_click(e), 
        animate_scale=ft.Animation(100, "easeOut"),
    )

    # --- Logic ---
    def update_ui(speed_mbps, is_download):
        limit = int(dl_slider.value) if is_download else int(ul_slider.value)
        
        if is_download:
            dl_speed_text.value = f"{speed_mbps:.1f}"
            dl_ring.value = min(speed_mbps / (limit * 1.2), 1.0)
        else:
            ul_speed_text.value = f"{speed_mbps:.1f}"
            ul_ring.value = min(speed_mbps / (limit * 1.2), 1.0)

        page.update()

    def enable_controls(enable):
        server_dropdown.disabled = not enable
        dl_slider.disabled = not enable
        ul_slider.disabled = not enable
        continuous_switch.disabled = not enable
        mode_selector.disabled = not enable
        
        if enable:
            btn_text.value = "START STRESS"
            btn_icon.name = ft.Icons.BOLT_ROUNDED
            start_container.scale = 1.0
            start_container.gradient.colors = [COLOR_RED, "#8b0000"]
        else:
            btn_text.value = "STOP STRESS"
            btn_icon.name = ft.Icons.STOP_ROUNDED
            start_container.scale = 0.98
            start_container.gradient.colors = ["#4A4A4A", "#2c2c2e"] 
        page.update()

    def test_loop(tester, func, args, continuous):
        while not stop_event.is_set():
            func(*args)
            if not continuous: break
            if stop_event.is_set(): break
            time.sleep(0.5)

    def master_controller(modes, server_url, dl_lim, ul_lim, continuous):
        threads = []
        
        if "download" in modes:
            t = threading.Thread(
                target=test_loop, 
                args=(dl_tester, dl_tester.run_download_once, (server_url, dl_lim, lambda s: update_ui(s, True)), continuous)
            )
            threads.append(t)
        
        if "upload" in modes:
             t = threading.Thread(
                target=test_loop, 
                args=(ul_tester, ul_tester.run_upload_once, (ul_lim, lambda s: update_ui(s, False)), continuous)
            )
             threads.append(t)
        
        for t in threads: t.start()
        for t in threads: t.join()
        
        enable_controls(True)

    def on_start_click(e):
        if not stop_event.is_set() and (dl_tester.running or ul_tester.running or btn_text.value == "STOP STRESS"):
            stop_event.set()
            dl_tester.stop()
            ul_tester.stop()
            btn_text.value = "STOPPING..."
            page.update()
        else:
            stop_event.clear()
            enable_controls(False)
            
            # Reset
            # Data clearing removed
            
            modes = mode_selector.selected
            if not modes:
                modes = {"download"}
                mode_selector.selected = {"download"}
            
            selected_name = server_dropdown.value
            server = next((s for s in SERVERS if s['name'] == selected_name), SERVERS[0])
            
            threading.Thread(
                target=master_controller,
                args=(modes, server['url'], int(dl_slider.value), int(ul_slider.value), continuous_switch.value),
                daemon=True
            ).start()
        page.update()

    # --- App Structure ---
    
    # App Bar with Menu
    page.appbar = ft.AppBar(
        leading=ft.IconButton(ft.Icons.MENU_ROUNDED, icon_color="white", on_click=show_drawer),
        leading_width=40,
        title=ft.Text("WOW STRESSER", weight=ft.FontWeight.W_900, color="white"),
        center_title=True,
        bgcolor="transparent",
        elevation=0,
    )

    page.add(
        ft.Column(
            controls=[
                ft.Container(height=40),
                ft.Container(
                    content=ft.Column([
                        ft.Container(content=gauge_stack, alignment=ft.alignment.center),
                        ft.Container(height=60),
                        # Chart removed
                        start_container,
                        ft.Container(height=30), # Bottom padding
                    ]),
                    padding=20,
                )
            ],
            scroll=ft.ScrollMode.HIDDEN
        )
    )

ft.app(target=main)
