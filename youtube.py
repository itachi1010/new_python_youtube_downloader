import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import logging
import sys
import os
import subprocess
import tempfile
import shutil
import platform
import zipfile
import urllib.request
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    stream=sys.stdout
)

class YouTubeDownloader:
    def __init__(self, master):
        self.master = master
        master.title("YouTube Video Downloader")
        master.geometry("700x600")
        
        # Setup variables
        self.url_var = tk.StringVar()
        self.output_dir_var = tk.StringVar()
        self.output_dir_var.set(os.path.join(os.path.expanduser("~"), "videos"))
        self.resolution_var = tk.StringVar()
        self.total_size = 0
        self.video_info_list = []
        self.use_simple_format = tk.BooleanVar(value=False)
        self.select_all_var = tk.BooleanVar(value=True)
        self.video_checkboxes = []
        self.video_selection = []
        
        # Setup FFmpeg
        self.ffmpeg_path = None
        self.ffmpeg_available = False
        self.setup_ffmpeg()
        
        # Create UI elements
        self._create_widgets()
        
        # Initialize video info display
        self.update_video_info_display()

    def setup_ffmpeg(self):
        """Setup FFmpeg by checking if it's installed or downloading it"""
        # First check if FFmpeg is already available in PATH
        if self._check_system_ffmpeg():
            self.ffmpeg_available = True
            return
            
        # Check if we have previously downloaded FFmpeg
        ffmpeg_dir = os.path.join(tempfile.gettempdir(), "youtube_downloader_ffmpeg")
        if os.path.exists(ffmpeg_dir):
            self._setup_ffmpeg_path(ffmpeg_dir)
            return
            
        # If not available, ask to download
        self.master.after(0, self._ask_download_ffmpeg)
    
    def _check_system_ffmpeg(self):
        """Check if FFmpeg is available on the system"""
        try:
            subprocess.run(
                ["ffmpeg", "-version"], 
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE,
                check=False
            )
            logging.info("System FFmpeg is available")
            return True
        except FileNotFoundError:
            logging.info("System FFmpeg is not available")
            return False
            
    def _ask_download_ffmpeg(self):
        """Ask the user if they want to download FFmpeg"""
        response = messagebox.askyesno(
            "FFmpeg not found",
            "FFmpeg is not installed, which is needed for best quality downloads.\n\n"
            "Would you like to download FFmpeg automatically?\n"
            "(This will download ~30-70MB depending on your OS)"
        )
        
        if response:
            # Show a progress window for the download
            self._create_progress_window()
            self.progress_label.config(text="Downloading FFmpeg...")
            
            # Start the download in a separate thread
            thread = threading.Thread(target=self._download_ffmpeg)
            thread.daemon = True
            thread.start()
        else:
            logging.info("User declined to download FFmpeg")
            
    def _download_ffmpeg(self):
        """Download FFmpeg binaries for the current OS"""
        try:
            # Create a temporary directory for FFmpeg
            ffmpeg_dir = os.path.join(tempfile.gettempdir(), "youtube_downloader_ffmpeg")
            os.makedirs(ffmpeg_dir, exist_ok=True)
            
            # Determine the download URL based on OS
            system = platform.system().lower()
            url = None
            zip_path = os.path.join(ffmpeg_dir, "ffmpeg.zip")
            
            if system == "windows":
                # Windows - use a small portable build
                url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
            elif system == "darwin":  # macOS
                # macOS - use a static build
                url = "https://evermeet.cx/ffmpeg/getrelease/zip"
            elif system == "linux":
                # Linux - use a static build
                url = "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
            else:
                raise Exception(f"Unsupported operating system: {system}")
                
            # Download FFmpeg
            logging.info(f"Downloading FFmpeg from {url}")
            self.master.after(0, lambda: self.progress_label.config(text=f"Downloading FFmpeg..."))
            
            # Download with progress tracking
            def reporthook(block_num, block_size, total_size):
                if total_size > 0:
                    percent = min(100, block_num * block_size * 100 / total_size)
                    self.master.after(0, lambda p=percent: self._update_download_progress(p))
            
            urllib.request.urlretrieve(url, zip_path, reporthook)
            
            # Extract FFmpeg
            self.master.after(0, lambda: self.progress_label.config(text="Extracting FFmpeg..."))
            self._extract_ffmpeg(zip_path, ffmpeg_dir, system)
            
            # Setup FFmpeg path
            self._setup_ffmpeg_path(ffmpeg_dir)
            
            # Close progress window
            self.master.after(0, self._close_progress_window)
            self.master.after(0, lambda: messagebox.showinfo("FFmpeg", "FFmpeg has been installed successfully!"))
            
        except Exception as e:
            logging.error(f"Error downloading FFmpeg: {e}")
            self.master.after(0, self._close_progress_window)
            self.master.after(0, lambda: messagebox.showerror("FFmpeg Download Error", str(e)))
    
    def _update_download_progress(self, percent):
        """Update download progress"""
        if hasattr(self, 'progress_bar'):
            if self.progress_bar['mode'] == 'indeterminate':
                self.progress_bar.stop()
                self.progress_bar['mode'] = 'determinate'
            self.progress_bar['value'] = percent
    
    def _extract_ffmpeg(self, zip_path, extract_dir, system):
        """Extract FFmpeg binaries"""
        if system == "windows" or system == "darwin":
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
        else:  # Linux
            # For Linux, we're using a tar.xz file
            subprocess.run(
                ["tar", "xf", zip_path, "-C", extract_dir],
                check=True
            )
    
    def _setup_ffmpeg_path(self, ffmpeg_dir):
        """Setup FFmpeg path based on the extracted files"""
        system = platform.system().lower()
        
        # Find ffmpeg executable in the directory
        for root, dirs, files in os.walk(ffmpeg_dir):
            for file in files:
                if file.startswith("ffmpeg") and (file.endswith(".exe") or not "." in file):
                    self.ffmpeg_path = os.path.join(root, file)
                    break
        
        if self.ffmpeg_path:
            # Check if it works
            try:
                subprocess.run(
                    [self.ffmpeg_path, "-version"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=True
                )
                logging.info(f"Using FFmpeg at {self.ffmpeg_path}")
                self.ffmpeg_available = True
                
                # Update UI if it exists
                if hasattr(self, 'ffmpeg_label'):
                    self.master.after(0, lambda: self.ffmpeg_label.config(
                        text="FFmpeg detected ✓", 
                        foreground="green"
                    ))
                
                return True
            except Exception as e:
                logging.error(f"Error with FFmpeg at {self.ffmpeg_path}: {e}")
        
        logging.error("Could not find or setup FFmpeg")
        return False

    def _create_widgets(self):
        """Create all the UI elements"""
        # URL input
        url_frame = ttk.Frame(self.master)
        url_frame.pack(fill=tk.X, padx=10, pady=10)
        
        ttk.Label(url_frame, text="Video URL:").pack(side=tk.LEFT)
        ttk.Entry(url_frame, textvariable=self.url_var, width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        ttk.Button(url_frame, text="Load", command=self.load_url).pack(side=tk.RIGHT)
        
        # Output directory selection
        dir_frame = ttk.Frame(self.master)
        dir_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Label(dir_frame, text="Output Directory:").pack(side=tk.LEFT)
        ttk.Entry(dir_frame, textvariable=self.output_dir_var, width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        ttk.Button(dir_frame, text="Browse", command=self.browse_output_dir).pack(side=tk.RIGHT)
        
        # Resolution dropdown and FFmpeg checkbox
        options_frame = ttk.Frame(self.master)
        options_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Label(options_frame, text="Resolution:").pack(side=tk.LEFT)
        self.resolution_dropdown = ttk.Combobox(options_frame, textvariable=self.resolution_var, state="readonly")
        self.resolution_dropdown.pack(side=tk.LEFT, padx=5)
        self.resolution_dropdown.bind("<<ComboboxSelected>>", self.update_size_estimates)
        
        # Add FFmpeg checkbox with appropriate text
        ffmpeg_text = "Use simple format (no FFmpeg required, may limit quality)"
        ttk.Checkbutton(
            options_frame, 
            text=ffmpeg_text,
            variable=self.use_simple_format, 
            command=self.update_resolution_options
        ).pack(side=tk.RIGHT, padx=5)
        
        # FFmpeg status indicator
        ffmpeg_status = "FFmpeg " + ("detected ✓" if self.ffmpeg_available else "not found ✗")
        ffmpeg_color = "green" if self.ffmpeg_available else "red"
        self.ffmpeg_label = ttk.Label(options_frame, text=ffmpeg_status, foreground=ffmpeg_color)
        self.ffmpeg_label.pack(side=tk.RIGHT, padx=5)
        
        # Selection controls for playlist
        playlist_frame = ttk.Frame(self.master)
        playlist_frame.pack(fill=tk.X, padx=10, pady=5)
        
        # Select all checkbox
        self.select_all_checkbox = ttk.Checkbutton(
            playlist_frame,
            text="Select All Videos",
            variable=self.select_all_var,
            command=self.toggle_select_all
        )
        self.select_all_checkbox.pack(side=tk.LEFT, padx=5)
        
        # Create a frame for the scrollable video info
        video_frame = ttk.LabelFrame(self.master, text="Video Information")
        video_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        # Create a canvas for scrolling
        self.canvas = tk.Canvas(video_frame)
        scrollbar = ttk.Scrollbar(video_frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # Frame inside the canvas for the video info
        self.video_info_frame = ttk.Frame(self.canvas)
        self.canvas_window = self.canvas.create_window((0, 0), window=self.video_info_frame, anchor="nw")
        
        # Configure the canvas to adjust the scrollregion when the frame changes size
        self.video_info_frame.bind("<Configure>", self._on_frame_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        
        # Download buttons
        button_frame = ttk.Frame(self.master)
        button_frame.pack(fill=tk.X, padx=10, pady=10)
        
        ttk.Button(button_frame, text="Download", command=self.download).pack(side=tk.RIGHT)
        ttk.Button(button_frame, text="Clear", command=self.clear).pack(side=tk.RIGHT, padx=5)
        
        # Status bar
        self.status_var = tk.StringVar()
        self.status_var.set("Ready")
        status_bar = ttk.Label(self.master, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Make the window resizable
        self.master.columnconfigure(0, weight=1)
        self.master.rowconfigure(0, weight=1)

    def _on_frame_configure(self, event):
        """Reset the scroll region to encompass the inner frame"""
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        """Resize the canvas window when the canvas is resized"""
        self.canvas.itemconfig(self.canvas_window, width=event.width)

    def toggle_select_all(self):
        """Toggle selection of all videos"""
        select_all = self.select_all_var.get()
        
        # Update all checkboxes
        for i, checkbox_var in enumerate(self.video_selection):
            checkbox_var.set(select_all)
            
        # Update size estimate
        self.update_size_estimates()

    def update_resolution_options(self):
        """Update the resolution dropdown based on the use_simple_format setting"""
        if not self.video_info_list:
            return
            
        # Keep the current resolution if possible
        current_resolution = self.resolution_var.get()
        
        # Get all available resolutions
        all_resolutions = self._get_available_resolutions()
        
        # Update the dropdown with all available resolutions
        self.resolution_dropdown['values'] = all_resolutions
        
        if current_resolution in all_resolutions:
            self.resolution_var.set(current_resolution)
        elif all_resolutions:
            self.resolution_var.set(all_resolutions[0])
        
        # Update size estimates
        self.update_size_estimates()    
        
        logging.info(f"Available resolutions: {all_resolutions}")

    def _get_available_resolutions(self):
        """Get all available resolutions from the video info"""
        if not self.video_info_list:
            return []
            
        # Extract all unique heights
        heights = set()
        
        for video_info in self.video_info_list:
            formats = video_info.get('formats', [])
            for fmt in formats:
                height = fmt.get('height')
                if height:
                    heights.add(height)
        
        # If no heights found, provide default options
        if not heights:
            return ['360p', '720p']
        
        # Convert to resolution strings and sort
        resolutions = sorted([f"{h}p" for h in heights if h is not None])
        
        return resolutions

    def get_format_size(self, video_info, height, use_simple=False):
        """Get the estimated size (in bytes) for a video at the given resolution."""
        if not video_info:
            return 0

        formats = video_info.get('formats', [])
        matching_formats = []

        for fmt in formats:
            fmt_height = fmt.get('height')
            if fmt_height and fmt_height <= height:
                if use_simple:
                    # only consider combined audio+video formats
                    if fmt.get('acodec') != 'none' and fmt.get('vcodec') != 'none':
                        matching_formats.append(fmt)
                else:
                    matching_formats.append(fmt)

        if not matching_formats:
            return 0

        max_size = 0
        for fmt in matching_formats:
            # normalize filesize fields, defaulting to 0 if they're missing or None
            size = fmt.get('filesize') or fmt.get('filesize_approx') or 0
            # now size is guaranteed to be an int (or float), never None
            if size > max_size:
                max_size = size

        return max_size


    def update_size_estimates(self, event=None):
        """Update size estimates based on selected resolution and videos"""
        if not self.video_info_list or not self.resolution_var.get():
            return
            
        try:
            # Get the selected resolution
            resolution = self.resolution_var.get()
            height = int(resolution.rstrip('p'))
            
            # Get format selection mode
            use_simple = self.use_simple_format.get()
            
            # Calculate total size for selected videos
            total_size = 0
            
            for i, video_info in enumerate(self.video_info_list):
                # Check if this video is selected
                is_selected = (i < len(self.video_selection) and 
                              self.video_selection[i].get())
                
                if is_selected:
                    # Get size for this video at the selected resolution
                    size = self.get_format_size(video_info, height, use_simple)
                    total_size += size
                    
                    # Update size label if it exists
                    if hasattr(self, 'size_labels') and i < len(self.size_labels):
                        size_mb = size / (1024 * 1024)
                        self.size_labels[i].config(text=f"{size_mb:.2f} MB")
            
            # Update total size
            self.total_size = total_size
            total_size_mb = total_size / (1024 * 1024)
            
            # Count selected videos
            selected_count = sum(var.get() for var in self.video_selection) if self.video_selection else 0
            
            # Update status bar
            self.status_var.set(
                f"Selected: {selected_count}/{len(self.video_info_list)} videos. "
                f"Total size: {total_size_mb:.2f} MB at {resolution}"
            )
            
        except Exception as e:
            logging.error(f"Error updating size estimates: {e}")

    def browse_output_dir(self):
        """Open a dialog to choose the output directory"""
        directory = filedialog.askdirectory(initialdir=self.output_dir_var.get())
        if directory:
            self.output_dir_var.set(directory)

    def load_url(self):
        """Load video information from the URL"""
        url = self.url_var.get().strip()
        if not url:
            messagebox.showerror("Error", "Please enter a YouTube URL")
            return
            
        # Clear previous video info
        self.video_info_list = []
        self.total_size = 0
        self.video_selection = []
        
        # Show loading indicator
        self.status_var.set("Loading video information...")
        self.master.update()
        
        # Create a thread to fetch video info
        thread = threading.Thread(target=self._fetch_info, args=(url,))
        thread.daemon = True
        thread.start()

    def _fetch_info(self, url):
        """Fetch video information from YouTube"""
        logging.info(f"Loading URL: {url}")
        logging.info("Fetching video info via yt-dlp...")
        
        try:
            # Options for yt-dlp
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': False,  # Get full info
                'skip_download': True,
            }
            
            # Extract video info
            with YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                
                # Handle both single videos and playlists
                if 'entries' in info:
                    # It's a playlist
                    self.video_info_list = [entry for entry in info['entries'] if entry is not None]
                else:
                    # It's a single video
                    self.video_info_list = [info]
                
                # Initialize video selection variables
                for _ in range(len(self.video_info_list)):
                    var = tk.BooleanVar(value=True)
                    self.video_selection.append(var)
                
                # Update the UI from the main thread
                self.master.after(0, self._update_ui_after_fetch)
        
        except Exception as e:
            logging.error(f"Error fetching video info: {e}")
            self.master.after(0, lambda: self.status_var.set(f"Error: {str(e)}"))

    def _update_ui_after_fetch(self):
        """Update the UI after fetching video info"""
        # Update the resolution dropdown
        self.update_resolution_options()
        
        # Update video info display
        self.update_video_info_display()
        
        # Set status message
        if self.video_info_list:
            video_count = len(self.video_info_list)
            total_size_mb = self.total_size / (1024 * 1024)
            self.status_var.set(f"Loaded {video_count} video(s). Total size: {total_size_mb:.2f} MB")
            logging.info(f"Total size: {total_size_mb:.2f} MB")
        else:
            self.status_var.set("No videos found")

    def update_video_info_display(self):
        """Update the video information display"""
        # Clear existing widgets
        for widget in self.video_info_frame.winfo_children():
            widget.destroy()
            
        # Clear existing references
        self.video_checkboxes = []
        self.size_labels = []
        
        # Get selected resolution for size estimates
        resolution = self.resolution_var.get()
        height = 720  # Default
        if resolution:
            try:
                height = int(resolution.rstrip('p'))
            except ValueError:
                pass
        
        # Add video info
        for i, video_info in enumerate(self.video_info_list):
            if not video_info:
                continue
                
            # Create a frame for this video
            video_frame = ttk.Frame(self.video_info_frame)
            video_frame.pack(fill=tk.X, padx=5, pady=5)
            
            # Create a checkbox for this video
            if i < len(self.video_selection):
                checkbox = ttk.Checkbutton(
                    video_frame, 
                    variable=self.video_selection[i],
                    command=self.update_size_estimates
                )
                checkbox.pack(side=tk.LEFT, padx=(0, 5))
                self.video_checkboxes.append(checkbox)
            
            # Video title
            title = video_info.get('title', 'Unknown Title')
            title_text = f"{i+1}. {title}"
            
            # Get size estimate for this video at current resolution
            size = self.get_format_size(
                video_info, 
                height, 
                self.use_simple_format.get()
            )
            size_mb = size / (1024 * 1024)
            
            # Create title label
            title_label = ttk.Label(video_frame, text=title_text, wraplength=500)
            title_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
            
            # Create size label
            size_label = ttk.Label(video_frame, text=f"{size_mb:.2f} MB")
            size_label.pack(side=tk.RIGHT, padx=5)
            self.size_labels.append(size_label)
            
            # Add a separator
            ttk.Separator(self.video_info_frame, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=5)
        
        # Log video info loaded
        if self.video_info_list:
            video_title = self.video_info_list[0].get('title', 'Unknown')
            size_mb = self.total_size / (1024 * 1024)
            logging.info(f"Loaded: {video_title} ({size_mb:.2f} MB)")

    def download(self):
        """Start downloading the selected videos"""
        if not self.video_info_list:
            messagebox.showerror("Error", "No videos loaded")
            return
            
        # Get selected videos
        selected_videos = []
        for i, var in enumerate(self.video_selection):
            if var.get() and i < len(self.video_info_list):
                selected_videos.append(self.video_info_list[i])
        
        if not selected_videos:
            messagebox.showerror("Error", "No videos selected")
            return
            
        resolution = self.resolution_var.get()
        output_dir = self.output_dir_var.get()
        
        # Check if output directory exists
        if not os.path.exists(output_dir):
            try:
                os.makedirs(output_dir)
            except Exception as e:
                messagebox.showerror("Error", f"Could not create output directory: {e}")
                return
        
        # Show download message
        self.status_var.set(f"Downloading {len(selected_videos)} videos to {output_dir} at {resolution}")
        logging.info(f"Downloading to {output_dir} at {resolution}")
        
        # Get the height value from the resolution string
        try:
            height = int(resolution.rstrip('p'))
        except ValueError:
            height = 720  # Default to 720p if parsing fails
        
        # Create a thread to download videos
        thread = threading.Thread(
            target=self._download_videos,
            args=(selected_videos, height, output_dir)
        )
        thread.daemon = True
        thread.start()

    def _download_videos(self, videos, height, output_dir):
        """Download the videos with the specified options"""
        use_simple = self.use_simple_format.get()
        
        # Log the format selection strategy
        if use_simple:
            logging.info("Using single-file format (user preference)")
        else:
            logging.info("Using best quality format (requires FFmpeg)")
        
        # Create progress window
        self.master.after(0, self._create_progress_window)
        
        for i, video_info in enumerate(videos):
            if not video_info:
                continue
                
            video_title = video_info.get('title', f"video_{i}")
            video_url = video_info.get('webpage_url', video_info.get('url'))
            
            if not video_url:
                logging.error(f"No URL found for video {video_title}")
                continue
            
            # Update progress
            self.master.after(0, lambda title=video_title: self._update_progress(title))
            
            try:
                # Define format selection based on checkbox
                if use_simple:
                    # Single file format that doesn't require FFmpeg
                    format_selection = f"best[height<={height}]/bestvideo[height<={height}]+bestaudio/best"
                else:
                    # Best quality that might require FFmpeg
                    format_selection = f"bestvideo[height<={height}]+bestaudio/best[height<={height}]/best"
                
                # Options for yt-dlp
                ydl_opts = {
                    'format': format_selection,
                    'outtmpl': os.path.join(output_dir, '%(title)s.%(ext)s'),
                    'noplaylist': True,
                    'quiet': False,
                    'no_warnings': True,
                }
                
                # Use our downloaded FFmpeg if available
                if self.ffmpeg_path and not self.ffmpeg_available:
                    ydl_opts['ffmpeg_location'] = os.path.dirname(self.ffmpeg_path)
                
                # Tell yt-dlp where to find FFmpeg if we downloaded it
                if self.ffmpeg_path:
                    ydl_opts['ffmpeg_location'] = os.path.dirname(self.ffmpeg_path)



                # Download the video
                logging.info(f"Downloading {video_title}...")
                with YoutubeDL(ydl_opts) as ydl:
                    ydl.download([video_url])
                
                logging.info(f"Downloaded {video_title}")
            
            except Exception as e:
                logging.error(f"Error downloading {video_title}: {e}")
                self.master.after(0, lambda e=e: messagebox.showerror("Download Error", str(e)))
        
        # Close progress window and update status
        self.master.after(0, self._close_progress_window)
        self.master.after(0, lambda: self.status_var.set("All downloads finished."))
        logging.info("All downloads finished.")

    def _create_progress_window(self):
        """Create a progress window"""
        self.progress_window = tk.Toplevel(self.master)
        self.progress_window.title("Download Progress")
        self.progress_window.geometry("400x100")
        self.progress_window.transient(self.master)
        self.progress_window.grab_set()
        
        # Progress label
        self.progress_label = ttk.Label(self.progress_window, text="Starting download...", wraplength=380)
        self.progress_label.pack(pady=10)
        
        # Progress bar
        self.progress_bar = ttk.Progressbar(self.progress_window, mode="indeterminate")
        self.progress_bar.pack(fill=tk.X, padx=10, pady=10)
        self.progress_bar.start()

    def _update_progress(self, title):
        """Update the progress window with the current video"""
        if hasattr(self, 'progress_label'):
            self.progress_label.config(text=f"Downloading: {title}")

    def _close_progress_window(self):
        """Close the progress window"""
        if hasattr(self, 'progress_window') and self.progress_window:
            self.progress_window.destroy()

    def clear(self):
        """Clear all inputs and video info"""
        self.url_var.set("")
        self.video_info_list = []
        self.total_size = 0
        self.resolution_dropdown['values'] = []
        self.resolution_var.set("")
        self.video_selection = []
        self.update_video_info_display()
        self.status_var.set("Ready")

def main():
    root = tk.Tk()
    app = YouTubeDownloader(root)
    root.mainloop()

if __name__ == "__main__":
    main()