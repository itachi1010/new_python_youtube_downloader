import threading
import customtkinter as ctk
from tkinter import filedialog, messagebox
import logging
import sys
import os
import subprocess
import tempfile
import zipfile
import platform
import urllib.request
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    stream=sys.stdout
)

# Global appearance settings
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class YouTubeDownloader(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("YouTube Video Downloader")
        self.geometry("750x650")

        # Variables
        self.url_var = ctk.StringVar()
        self.output_dir_var = ctk.StringVar(value=os.path.join(os.path.expanduser("~"), "videos"))
        self.resolution_var = ctk.StringVar()
        self.use_simple_format = ctk.BooleanVar(value=False)
        self.select_all_var = ctk.BooleanVar(value=True)
        self.status = ctk.StringVar(value="Ready")

        # Data
        self.video_info_list = []
        self.video_selection = []
        self.total_size = 0

        # FFmpeg
        self.ffmpeg_path = None
        self.ffmpeg_available = False

        # Build UI first so ff_label exists
        self._create_widgets()
        # Then setup FFmpeg which updates ff_label
        self.setup_ffmpeg()
        # Finally populate video list display
        self.update_video_info_display()

    def choose_resolution(self, info, desired_h):
        """
        Determine the closest matching resolution for a video.
        If desired_h not available, prompt user to choose lower or higher.
        """
        # Collect available heights
        heights = sorted({f.get('height') for f in info.get('formats', []) if f.get('height')})
        if desired_h in heights:
            return desired_h
        if not heights:
            return 0
        # Find lower and higher
        lowers = [h for h in heights if h < desired_h]
        highers = [h for h in heights if h > desired_h]
        lower = max(lowers) if lowers else None
        higher = min(highers) if highers else None
        # Prompt user
        title = info.get('title', 'Video')
        if lower is not None and higher is not None:
            use_lower = messagebox.askyesno(
                "Resolution not available",
                f"\"{title}\" doesn't support {desired_h}p. Use lower {lower}p? (No will use {higher}p)"
            )
            return lower if use_lower else higher
        if lower is not None:
            messagebox.showinfo(
                "Resolution not available",
                f"\"{title}\" only supports up to {lower}p. Using {lower}p."
            )
            return lower
        if higher is not None:
            messagebox.showinfo(
                "Resolution not available",
                f"\"{title}\" only supports {higher}p and above. Using {higher}p."
            )
            return higher
        return 0

    def update_size_estimates(self, _=None):
        """Update status bar with total size, using fallback resolutions per video."""
        if not self.video_info_list or not self.resolution_var.get():
            return
        try:
            desired = int(self.resolution_var.get().rstrip('p'))
            use_simple = self.use_simple_format.get()
            total = 0
            for i, info in enumerate(self.video_info_list):
                if not self.video_selection[i].get():
                    continue
                # Choose best fallback resolution
                chosen = self.choose_resolution(info, desired)
                size = self.get_format_size(info, chosen, use_simple)
                total += size
            self.total_size = total
            mb = total / (1024 * 1024)
            sel = sum(v.get() for v in self.video_selection)
            self.status.set(f"Selected {sel}/{len(self.video_selection)} — {mb:.2f} MB")
        except Exception as e:
            logging.error(f"Error updating size estimates: {e}")

    def update_video_info_display(self):
        """Refresh the list of videos with their sizes, applying fallback resolutions."""
        for w in self.scroll_frame.winfo_children():
            w.destroy()
        if not self.resolution_var.get():
            return
        desired = int(self.resolution_var.get().rstrip('p'))
        use_simple = self.use_simple_format.get()
        for i, info in enumerate(self.video_info_list):
            fr = ctk.CTkFrame(self.scroll_frame, corner_radius=6)
            fr.pack(fill="x", pady=5, padx=5)
            cb = ctk.CTkCheckBox(
                fr,
                text=info.get('title', ''),
                variable=self.video_selection[i],
                command=self.update_size_estimates
            )
            cb.pack(side="left", fill="x", expand=True)
            # Determine fallback resolution for this video
            chosen = self.choose_resolution(info, desired)
            size_mb = self.get_format_size(info, chosen, use_simple) / (1024 * 1024)
            lbl = ctk.CTkLabel(fr, text=f"{size_mb:.2f} MB")
            lbl.pack(side="right", padx=5)


    def __init__(self):
        super().__init__()
        self.title("YouTube Video Downloader")
        self.geometry("750x650")

        # Variables
        self.url_var = ctk.StringVar()
        self.output_dir_var = ctk.StringVar(value=os.path.join(os.path.expanduser("~"), "videos"))
        self.resolution_var = ctk.StringVar()
        self.use_simple_format = ctk.BooleanVar(value=False)
        self.select_all_var = ctk.BooleanVar(value=True)
        self.status = ctk.StringVar(value="Ready")

        # Data
        self.video_info_list = []
        self.video_selection = []
        self.total_size = 0

        # FFmpeg
        self.ffmpeg_path = None
        self.ffmpeg_available = False

        # Build UI first so ff_label exists
        self._create_widgets()
        # Then setup FFmpeg which updates ff_label
        self.setup_ffmpeg()
        # Finally populate video list display
        self.update_video_info_display()

    def setup_ffmpeg(self):
        if self._check_system_ffmpeg():
            self.ffmpeg_available = True
            self.ff_label.configure(text="FFmpeg: system ✓", text_color="green")
            return
        temp_dir = os.path.join(tempfile.gettempdir(), "youtube_downloader_ffmpeg")
        if os.path.exists(temp_dir) and self._setup_ffmpeg_path(temp_dir):
            self.ffmpeg_available = True
            self.ff_label.configure(text="FFmpeg: downloaded ✓", text_color="green")
            return
        self.after(100, self._ask_download_ffmpeg)

    def _check_system_ffmpeg(self):
        try:
            subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            return True
        except FileNotFoundError:
            return False

    def _ask_download_ffmpeg(self):
        if messagebox.askyesno(
            "FFmpeg not found",
            "FFmpeg is needed for best quality. Download automatically? (~30-70MB)"
        ):
            self._create_progress_window()
            threading.Thread(target=self._download_ffmpeg, daemon=True).start()

    def _download_ffmpeg(self):
        try:
            ff_dir = os.path.join(tempfile.gettempdir(), "youtube_downloader_ffmpeg")
            os.makedirs(ff_dir, exist_ok=True)
            system = platform.system().lower()
            if system == "windows":
                url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
            elif system == "darwin":
                url = "https://evermeet.cx/ffmpeg/getrelease/zip"
            else:
                url = "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
            zip_path = os.path.join(ff_dir, "ffmpeg.zip")
            urllib.request.urlretrieve(url, zip_path, self._progress_hook)
            self._extract_ffmpeg(zip_path, ff_dir, system)
            self._setup_ffmpeg_path(ff_dir)
            self.ffmpeg_available = True
            self.after(0, lambda: self.ff_label.configure(text="FFmpeg: downloaded ✓", text_color="green"))
        except Exception as e:
            logging.error(f"FFmpeg download error: {e}")
            self.after(0, lambda: messagebox.showerror("Error", str(e)))
        finally:
            self.after(0, self._close_progress_window)

    def _progress_hook(self, bn, bs, ts):
        if ts and hasattr(self, 'progress_bar'):
            percent = min(100, bn * bs * 100 / ts)
            self.after(0, lambda p=percent: self.progress_bar.set(p))

    def _extract_ffmpeg(self, path, out, system):
        if system in ("windows", "darwin"):
            with zipfile.ZipFile(path, 'r') as z:
                z.extractall(out)
        else:
            subprocess.run(["tar", "xf", path, "-C", out], check=True)

    def _setup_ffmpeg_path(self, directory):
        for root, _, files in os.walk(directory):
            for f in files:
                if f.startswith("ffmpeg") and (f.endswith('.exe') or '.' not in f):
                    self.ffmpeg_path = os.path.join(root, f)
                    return True
        return False

    def _create_widgets(self):
        # Top: URL input
        tf = ctk.CTkFrame(self, corner_radius=8)
        tf.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(tf, text="Video URL:").pack(side="left", padx=5)
        ctk.CTkEntry(tf, textvariable=self.url_var).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(tf, text="Load", command=self.load_url).pack(side="right", padx=5)

        # Directory selection
        df = ctk.CTkFrame(self, corner_radius=8)
        df.pack(fill="x", padx=20, pady=5)
        ctk.CTkLabel(df, text="Save to:").pack(side="left", padx=5)
        ctk.CTkEntry(df, textvariable=self.output_dir_var).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(df, text="Browse", command=self.browse_output_dir).pack(side="right", padx=5)

        # Options: resolution, simple format, ffmpeg status
        of = ctk.CTkFrame(self, corner_radius=8)
        of.pack(fill="x", padx=20, pady=5)
        ctk.CTkLabel(of, text="Resolution:").pack(side="left", padx=5)
        self.res_menu = ctk.CTkOptionMenu(of, variable=self.resolution_var, values=[], command=lambda _: self.update_size_estimates())
        self.res_menu.pack(side="left", padx=5)
        ctk.CTkCheckBox(of, text="Simple format", variable=self.use_simple_format, command=self.update_resolution_options).pack(side="left", padx=5)
        self.ff_label = ctk.CTkLabel(of, text="FFmpeg: checking…")
        self.ff_label.pack(side="right", padx=5)

        # Video list display
        lf = ctk.CTkFrame(self, corner_radius=8)
        lf.pack(fill="both", expand=True, padx=20, pady=10)
        self.scroll_frame = ctk.CTkScrollableFrame(lf, corner_radius=8)
        self.scroll_frame.pack(fill="both", expand=True)

        # Footer: select all, download, clear
        ff = ctk.CTkFrame(self, corner_radius=8)
        ff.pack(fill="x", padx=20, pady=10)
        ctk.CTkCheckBox(ff, text="Select All", variable=self.select_all_var, command=self.toggle_select_all).pack(side="left", padx=5)
        ctk.CTkButton(ff, text="Download", command=self.download).pack(side="right", padx=5)
        ctk.CTkButton(ff, text="Clear", command=self.clear).pack(side="right")

        # Status bar
        ctk.CTkLabel(self, textvariable=self.status, anchor="w").pack(fill="x", side="bottom", padx=20, pady=5)

    def load_url(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showerror("Error", "Enter YouTube URL")
            return
        self.video_info_list.clear()
        self.video_selection.clear()
        self.status.set("Loading info…")
        threading.Thread(target=self._fetch_info, args=(url,), daemon=True).start()

    def _fetch_info(self, url):
        try:
            opts = {'quiet': True, 'no_warnings': True, 'skip_download': True}
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            entries = info.get('entries') or [info]
            self.video_info_list = [e for e in entries if e]
            self.video_selection = [ctk.BooleanVar(value=True) for _ in self.video_info_list]
            self.after(0, self._update_ui_after_fetch)
        except Exception as e:
            logging.error(e)
            self.after(0, lambda: self.status.set(f"Error: {e}"))

    def _update_ui_after_fetch(self):
        self.update_resolution_options()
        self.update_video_info_display()
        self.status.set(f"Loaded {len(self.video_info_list)} videos")

    def update_resolution_options(self):
        heights = {f.get('height') for info in self.video_info_list for f in info.get('formats', []) if f.get('height')}
        vals = sorted(f"{h}p" for h in heights)
        self.res_menu.configure(values=vals)
        if vals:
            self.resolution_var.set(vals[0])
        self.update_size_estimates()

    def update_size_estimates(self):
        fmt = self.resolution_var.get()
        h = int(fmt.rstrip('p')) if fmt else 0
        total = 0
        for i, info in enumerate(self.video_info_list):
            if self.video_selection[i].get():
                total += self.get_format_size(info, h, self.use_simple_format.get())
        self.total_size = total
        mb = total / 1024 / 1024
        sel = sum(v.get() for v in self.video_selection)
        self.status.set(f"Selected {sel}/{len(self.video_selection)} — {mb:.2f} MB")

    def get_format_size(self, info, h, simple):
        fmts = [f for f in info.get('formats', []) if f.get('height') and f['height'] <= h]
        if simple:
            fmts = [f for f in fmts if f.get('acodec') != 'none' and f.get('vcodec') != 'none']
        sizes = [(f.get('filesize') or f.get('filesize_approx') or 0) for f in fmts]
        return max(sizes or [0])

    def update_video_info_display(self):
        for w in self.scroll_frame.winfo_children():
            w.destroy()
        for i, info in enumerate(self.video_info_list):
            fr = ctk.CTkFrame(self.scroll_frame, corner_radius=6)
            fr.pack(fill="x", pady=5, padx=5)
            cb = ctk.CTkCheckBox(fr, text=info.get('title', ''), variable=self.video_selection[i], command=self.update_size_estimates)
            cb.pack(side="left", fill="x", expand=True)
            size = self.get_format_size(info, int(self.resolution_var.get().rstrip('p')), self.use_simple_format.get()) / 1024 / 1024
            lbl = ctk.CTkLabel(fr, text=f"{size:.2f} MB")
            lbl.pack(side="right", padx=5)

    def toggle_select_all(self):
        val = self.select_all_var.get()
        for v in self.video_selection:
            v.set(val)
        self.update_size_estimates()

    def browse_output_dir(self):
        d = filedialog.askdirectory(initialdir=self.output_dir_var.get())
        if d:
            self.output_dir_var.set(d)

    def download(self):
        outs = self.output_dir_var.get()
        os.makedirs(outs, exist_ok=True)
        h = int(self.resolution_var.get().rstrip('p')) if self.resolution_var.get() else 0
        opts = {
            'format': (f"best[height<={h}]+bestaudio/best" if not self.use_simple_format.get() else f"best[height<={h}]/best"),
            'outtmpl': os.path.join(outs, '%(title)s.%(ext)s'),
            'noplaylist': True
        }
        if self.ffmpeg_path:
            opts['ffmpeg_location'] = os.path.dirname(self.ffmpeg_path)
        self._create_progress_window()
        threading.Thread(target=self._download_videos, args=(opts,), daemon=True).start()

    def _download_videos(self, opts):
        for info, var in zip(self.video_info_list, self.video_selection):
            if not var.get():
                continue
            url = info.get('webpage_url') or info.get('url')
            self.after(0, lambda t=info.get('title'): self._update_progress(t))
            try:
                with YoutubeDL(opts) as ydl:
                    ydl.download([url])
            except DownloadError as e:
                logging.error(e)
        self.after(0, self._close_progress_window)
        self.after(0, lambda: self.status.set("All downloads finished."))

    def _create_progress_window(self):
        self.prow = ctk.CTkToplevel(self)
        self.prow.geometry("400x100")
        self.prow.grab_set()
        self.progress_bar = ctk.CTkProgressBar(self.prow, width=300)
        self.progress_bar.pack(pady=20)

    def _update_progress(self, title):
        if hasattr(self, 'progress_bar'):
            self.progress_bar.set(0)
        self.prow.title(f"Downloading {title}")

    def _close_progress_window(self):
        if hasattr(self, 'prow'):
            self.prow.destroy()

    def clear(self):
        self.url_var.set("")
        self.video_info_list.clear()
        self.video_selection.clear()
        self.update_video_info_display()
        self.status.set("Ready")

if __name__ == "__main__":
    app = YouTubeDownloader()
    app.mainloop()
