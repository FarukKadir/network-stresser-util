import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import subprocess
import re
from bandwidth_test import BandwidthTester, SERVERS
from upload_test import UploadTester

class BandwidthApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bandwidth Manager")
        self.root.geometry("500x550")
        self.root.resizable(False, False)
        
        # Testers
        self.download_tester = BandwidthTester()
        self.upload_tester = UploadTester()
        self.running_ping = True
        
        # Styles
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TLabel", font=("Helvetica", 10))
        style.configure("TButton", font=("Helvetica", 10))
        style.configure("Header.TLabel", font=("Helvetica", 12, "bold"))
        style.configure("Status.TLabel", font=("Helvetica", 10), foreground="#333")
        
        # Main Container
        main_frame = ttk.Frame(root, padding="20")
        main_frame.pack(fill="both", expand=True)
        
        # Header
        ttk.Label(main_frame, text="Network Performance Test", style="Header.TLabel").pack(pady=(0, 20))

        # Ping Section
        self._create_ping_frame(main_frame)
        
        # Download Section
        self._create_download_frame(main_frame)
        
        # Upload Section
        self._create_upload_frame(main_frame)
        
        # Logs
        self._create_log_frame(main_frame)
        
        # Start Ping Thread
        self.ping_thread = threading.Thread(target=self._monitor_ping, daemon=True)
        self.ping_thread.start()
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _create_section_frame(self, parent, title):
        frame = ttk.LabelFrame(parent, text=title, padding=15)
        frame.pack(fill="x", pady=10)
        return frame

    def _create_ping_frame(self, parent):
        frame = self._create_section_frame(parent, "Connectivity")
        
        container = ttk.Frame(frame)
        container.pack(fill="x")
        
        ttk.Label(container, text="Target: google.com").pack(side="left")
        self.ping_lbl = ttk.Label(container, text="Latency: -- ms", font=("Helvetica", 10, "bold"))
        self.ping_lbl.pack(side="right")

    def _create_download_frame(self, parent):
        frame = self._create_section_frame(parent, "Download")
        
        # Grid Layout
        frame.columnconfigure(1, weight=1)
        
        ttk.Label(frame, text="Limit (Mbps):").grid(row=0, column=0, padx=(0, 10), sticky="w")
        self.dl_limit_var = tk.StringVar(value="300")
        entry = ttk.Entry(frame, textvariable=self.dl_limit_var, width=10)
        entry.grid(row=0, column=1, sticky="w")
        
        self.dl_btn = ttk.Button(frame, text="Start Download", command=self.toggle_download)
        self.dl_btn.grid(row=0, column=2, padx=(10, 0))
        
        ttk.Label(frame, text="Server:", style="Status.TLabel").grid(row=1, column=0, sticky="w", pady=(10, 0))
        
        server_names = [s['name'] for s in SERVERS]
        self.dl_server_combo = ttk.Combobox(frame, values=server_names, state="readonly", width=25)
        self.dl_server_combo.grid(row=1, column=1, columnspan=2, sticky="w", pady=(10, 0))
        if server_names:
            self.dl_server_combo.current(0)
        
        self.dl_speed_lbl = ttk.Label(frame, text="Current Speed: 0.00 Mbps", style="Status.TLabel")
        self.dl_speed_lbl.grid(row=3, column=0, columnspan=3, sticky="w", pady=(5, 0))

    def _create_upload_frame(self, parent):
        frame = self._create_section_frame(parent, "Upload")
        
        frame.columnconfigure(1, weight=1)
        
        ttk.Label(frame, text="Limit (Mbps):").grid(row=0, column=0, padx=(0, 10), sticky="w")
        self.ul_limit_var = tk.StringVar(value="150")
        entry = ttk.Entry(frame, textvariable=self.ul_limit_var, width=10)
        entry.grid(row=0, column=1, sticky="w")
        
        self.ul_btn = ttk.Button(frame, text="Start Upload", command=self.toggle_upload)
        self.ul_btn.grid(row=0, column=2, padx=(10, 0))
        
        self.ul_speed_lbl = ttk.Label(frame, text="Current Speed: 0.00 Mbps", style="Status.TLabel")
        self.ul_speed_lbl.grid(row=1, column=0, columnspan=3, sticky="w", pady=(10, 0))

    def _create_log_frame(self, parent):
        frame = ttk.LabelFrame(parent, text="Activity Log", padding=10)
        frame.pack(fill="both", expand=True, pady=10)
        
        self.log_text = tk.Text(frame, height=8, state="disabled", font=("Courier", 9))
        scrollbar = ttk.Scrollbar(frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def log(self, message):
        self.log_text.config(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def toggle_download(self):
        if self.download_tester.running:
            self.download_tester.stop()
            self.dl_btn.config(text="Start Download")
            self.dl_server_combo.config(state="readonly") # Re-enable selection
            self.log("Download stopped by user.")
        else:
            try:
                limit = int(self.dl_limit_var.get())
                
                # Get selected server
                selected_name = self.dl_server_combo.get()
                server = next((s for s in SERVERS if s['name'] == selected_name), SERVERS[0])
                
                self.download_tester.url = server['url']
                
                self.download_tester.start(limit, self.update_dl_speed)
                self.dl_btn.config(text="Stop Download")
                self.dl_server_combo.config(state="disabled") # Disable selection while running
                self.log(f"Starting download test (Limit: {limit} Mbps) from {server['name']}...")
            except ValueError:
                messagebox.showerror("Error", "Please enter a valid numeric limit.")

    def toggle_upload(self):
        if self.upload_tester.running:
            self.upload_tester.stop()
            self.ul_btn.config(text="Start Upload")
            self.log("Upload stopped by user.")
        else:
            try:
                limit = int(self.ul_limit_var.get())
                self.upload_tester.start(limit, self.update_ul_speed)
                self.ul_btn.config(text="Stop Upload")
                self.log(f"Starting upload test (Limit: {limit} Mbps)...")
            except ValueError:
                messagebox.showerror("Error", "Please enter a valid numeric limit.")

    def update_dl_speed(self, speed):
        self.root.after(0, lambda: self.dl_speed_lbl.config(text=f"Current Speed: {speed:.2f} Mbps"))

    def update_ul_speed(self, speed):
        self.root.after(0, lambda: self.ul_speed_lbl.config(text=f"Current Speed: {speed:.2f} Mbps"))

    def _monitor_ping(self):
        while self.running_ping:
            try:
                # Run ping -c 1
                result = subprocess.run(
                    ["ping", "-c", "1", "google.com"], 
                    capture_output=True, 
                    text=True, 
                    timeout=2
                )
                if result.returncode == 0:
                    # Parse time=xx.x ms
                    match = re.search(r"time=([\d.]+)\s*ms", result.stdout)
                    if match:
                        latency = match.group(1)
                        self.root.after(0, lambda: self.ping_lbl.config(text=f"Latency: {latency} ms", foreground="green"))
                    else:
                         self.root.after(0, lambda: self.ping_lbl.config(text="Latency: N/A", foreground="orange"))
                else:
                    self.root.after(0, lambda: self.ping_lbl.config(text="Latency: Error", foreground="red"))
            except Exception:
                pass
            time.sleep(1)

    def on_close(self):
        self.running_ping = False
        if self.download_tester.running:
            self.download_tester.stop()
        if self.upload_tester.running:
            self.upload_tester.stop()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = BandwidthApp(root)
    root.mainloop()
