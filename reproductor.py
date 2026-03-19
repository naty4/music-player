import customtkinter as ctk
import yt_dlp
import vlc
import threading
import json
import os
import tkinter as tk
from pynput import keyboard
import time
import random

# --- CONFIGURACIÓN VISUAL ---
COLOR_BG = "#0D0D12"         
COLOR_SIDEBAR = "#16161D"    
COLOR_MAIN = "#8A2BE2"       # Violeta PROJECT
COLOR_LIGHT = "#BC8CF2"      # Violeta claro
COLOR_TEXT = "#D1D1D6"       

ctk.set_appearance_mode("dark")

DB_FILE = "mis_playlists.json" 
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_PATH = os.path.join(BASE_DIR, "bin")
FFMPEG_PATH = os.path.join(BIN_PATH, "ffmpeg.exe")
DENO_PATH = os.path.join(BIN_PATH, "deno.exe")

# Fix para encontrar VLC 64-bits en Windows
if os.name == 'nt':
    vlc_path = r'C:\Program Files\VideoLAN\VLC'
    if os.path.exists(vlc_path):
        os.add_dll_directory(vlc_path)

class MusicPlayerIntegrated(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Music Player")
        self.geometry("1250x750") # Un poco más grande para el video integrado
        self.configure(fg_color=COLOR_BG)

        # --- Lógica de Estados ---
        self.is_shuffle = False
        self.repeat_mode = 0  
        self.video_visible = False
        self.original_playlist = []
        
        # --- Audio Engine (Argumentos optimizados para video incrustado) ---
        vlc_args = "--quiet --network-caching=2000 --vout=drawable"
        self.instance = vlc.Instance(vlc_args)
        self.player = self.instance.media_player_new()
        
        self.playlist_data = [] 
        self.mis_playlists = self.load_db() 
        self.current_index = -1
        self.is_dragging = False

        self.setup_keyboard_controls()

        # --- PANELES AJUSTABLES ---
        self.paned = tk.PanedWindow(self, orient=tk.HORIZONTAL, bg="#1A1A22", sashwidth=4, bd=0)
        self.paned.pack(fill="both", expand=True)

        # 1. Section: LIBRARY
        self.sidebar = ctk.CTkFrame(self.paned, corner_radius=0, fg_color=COLOR_SIDEBAR)
        ctk.CTkLabel(self.sidebar, text="LIBRARY", font=("Consolas", 20, "bold"), text_color=COLOR_MAIN).pack(pady=(30, 10))
        self.url_entry = ctk.CTkEntry(self.sidebar, placeholder_text="Paste link...", fg_color=COLOR_BG, border_color=COLOR_MAIN)
        self.url_entry.pack(pady=10, padx=20, fill="x")
        ctk.CTkButton(self.sidebar, text="ADD PLAYLIST", font=("Consolas", 12, "bold"), fg_color=COLOR_MAIN, command=self.import_new_list).pack(pady=(0, 20), padx=20, fill="x")
        self.playlists_frame = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        self.playlists_frame.pack(expand=True, fill="both", padx=10, pady=10)

        # 2. Section: TRACK LIST
        self.songs_view = ctk.CTkFrame(self.paned, corner_radius=0, fg_color=COLOR_BG)
        ctk.CTkLabel(self.songs_view, text="TRACK LIST", font=("Consolas", 16), text_color=COLOR_TEXT).pack(pady=15)
        self.song_listbox = ctk.CTkScrollableFrame(self.songs_view, fg_color="#111118")
        self.song_listbox.pack(expand=True, fill="both", padx=10, pady=10)

        # 3. Section: PLAYER (Rediseñado para grid y video integrado)
        self.player_ctrl = ctk.CTkFrame(self.paned, corner_radius=0, fg_color=COLOR_SIDEBAR)
        
        # Configuramos el grid del panel del reproductor
        self.player_ctrl.grid_rowconfigure(0, weight=1) # Fila del Video (expandible)
        self.player_ctrl.grid_rowconfigure(1, weight=0) # Fila de Controles (fija)
        self.player_ctrl.grid_columnconfigure(0, weight=1)

        # --- Zona de Video Integrado (Fila 0) ---
        self.video_container = tk.Frame(self.player_ctrl, bg="black", highlightthickness=1, highlightbackground="#2C2C35")
        self.video_container.grid(row=0, column=0, sticky="nsew", padx=15, pady=15)
        
        # Canvas donde VLC dibujará
        self.video_canvas = tk.Canvas(self.video_container, bg="black", highlightthickness=0)
        self.video_canvas.pack(fill="both", expand=True)
        
        # --- Zona de Controles (Fila 1) ---
        self.controls_ui_frame = ctk.CTkFrame(self.player_ctrl, fg_color="transparent")
        self.controls_ui_frame.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 15))

        # Título y Estado
        self.status_label = ctk.CTkLabel(self.controls_ui_frame, text="READY", text_color=COLOR_MAIN, font=("Consolas", 11))
        self.status_label.pack(pady=(10, 0))
        self.title_label = ctk.CTkLabel(self.controls_ui_frame, text="No Song Selected", font=("Consolas", 16, "bold"), text_color=COLOR_TEXT, wraplength=280)
        self.title_label.pack(pady=15)

        # Barra de tiempo
        self.time_label = ctk.CTkLabel(self.controls_ui_frame, text="00:00 / 00:00", font=("Consolas", 12), text_color=COLOR_LIGHT)
        self.time_label.pack()
        self.progress_slider = ctk.CTkSlider(self.controls_ui_frame, from_=0, to=1000, button_color=COLOR_MAIN, progress_color=COLOR_MAIN, command=self.seek_audio)
        self.progress_slider.set(0)
        self.progress_slider.pack(pady=10, fill="x")
        self.progress_slider.bind("<ButtonPress-1>", lambda e: setattr(self, 'is_dragging', True))
        self.progress_slider.bind("<ButtonRelease-1>", lambda e: setattr(self, 'is_dragging', False))

        # Botones de Modo (Shuffle/Repeat)
        self.modes_frame = ctk.CTkFrame(self.controls_ui_frame, fg_color="transparent")
        self.modes_frame.pack(pady=5)
        self.shuffle_btn = ctk.CTkButton(self.modes_frame, text="SHUFFLE", width=80, height=25, font=("Consolas", 10), fg_color="#23232D", command=self.toggle_shuffle)
        self.shuffle_btn.grid(row=0, column=0, padx=5)
        self.repeat_btn = ctk.CTkButton(self.modes_frame, text="REPEAT: OFF", width=100, height=25, font=("Consolas", 10), fg_color="#23232D", command=self.toggle_repeat)
        self.repeat_btn.grid(row=0, column=1, padx=5)

        # Controles Principales
        self.btns_frame = ctk.CTkFrame(self.controls_ui_frame, fg_color="transparent")
        self.btns_frame.pack(pady=15)
        btn_style = {"width": 60, "fg_color": "transparent", "border_width": 1, "border_color": COLOR_MAIN, "text_color": COLOR_MAIN}
        ctk.CTkButton(self.btns_frame, text="PREV", command=self.prev_song, **btn_style).grid(row=0, column=0, padx=5)
        ctk.CTkButton(self.btns_frame, text="PLAY", width=110, fg_color=COLOR_MAIN, text_color="white", command=self.toggle_play).grid(row=0, column=1, padx=5)
        ctk.CTkButton(self.btns_frame, text="NEXT", command=self.next_song, **btn_style).grid(row=0, column=2, padx=5)
        
        ctk.CTkButton(self.controls_ui_frame, text="STOP (■)", fg_color="transparent", border_width=1, border_color="#FF3333", text_color="#FF3333", hover_color="#330000", command=self.stop_music).pack(pady=5)

        # Volumen
        self.vol_slider = ctk.CTkSlider(self.controls_ui_frame, from_=0, to=100, width=220, progress_color=COLOR_MAIN, button_color=COLOR_LIGHT, command=self.set_volume)
        self.vol_slider.set(70)
        self.vol_slider.pack(pady=15)

        # Panes Config
        self.paned.add(self.sidebar, width=320)
        self.paned.add(self.songs_view, width=540)
        self.paned.add(self.player_ctrl, width=360)

        # Vincular el ID de la ventana de video UNA VEZ que esté dibujada
        self.after(1000, self._attach_vlc_to_canvas)

        self.refresh_playlists_ui()
        self.update_timer()
        self.check_playback_end()

    # --- Lógica de Video Integrado ---
    def _attach_vlc_to_canvas(self):
        """Engancha el renderizado de VLC al Canvas integrado en la UI"""
        h_id = self.video_canvas.winfo_id()
        if os.name == 'nt':
            self.player.set_hwnd(h_id)
        else:
            self.player.set_xwindow(h_id)
        print(f"VLC integrado enganchado a Canvas ID: {h_id}")

    # --- Lógica de Modos (Shuffle/Repeat) ---
    def toggle_shuffle(self):
        if not self.playlist_data: return
        self.is_shuffle = not self.is_shuffle
        if self.is_shuffle:
            self.original_playlist = self.playlist_data.copy()
            random.shuffle(self.playlist_data)
            self.shuffle_btn.configure(fg_color=COLOR_MAIN, text_color="white")
        else:
            self.playlist_data = self.original_playlist.copy()
            self.shuffle_btn.configure(fg_color="#23232D", text_color=COLOR_TEXT)
        self.draw_song_list()

    def toggle_repeat(self):
        self.repeat_mode = (self.repeat_mode + 1) % 3
        modes = {0: ("REPEAT: OFF", "#23232D"), 1: ("REPEAT: ALL", COLOR_MAIN), 2: ("REPEAT: ONE", COLOR_LIGHT)}
        txt, color = modes[self.repeat_mode]
        self.repeat_btn.configure(text=txt, fg_color=color, text_color="white" if self.repeat_mode > 0 else COLOR_TEXT)

    def check_playback_end(self):
        if self.player.get_state() == vlc.State.Ended:
            if self.repeat_mode == 2: # Repeat One
                self.load_song(self.current_index)
            else:
                self.next_song()
        self.after(1000, self.check_playback_end)

    def next_song(self):
        if not self.playlist_data: return
        next_idx = self.current_index + 1
        if next_idx >= len(self.playlist_data):
            if self.repeat_mode == 1: # Repeat All
                next_idx = 0
            else:
                self.stop_music()
                return
        self.load_song(next_idx)

    # --- Lógica Base ---
    def load_db(self):
        try:
            if os.path.exists(DB_FILE):
                with open(DB_FILE, "r") as f: return json.load(f)
            return {}
        except: return {}

    def save_db(self):
        with open(DB_FILE, "w") as f: json.dump(self.mis_playlists, f)

    def refresh_playlists_ui(self):
        for w in self.playlists_frame.winfo_children(): w.destroy()
        for name, url in self.mis_playlists.items():
            container = ctk.CTkFrame(self.playlists_frame, fg_color="transparent")
            container.pack(fill="x", pady=2)
            btn_text = f"> {name}" if len(name) < 25 else f"> {name[:22]}..."
            ctk.CTkButton(container, text=btn_text, fg_color="transparent", anchor="w", text_color=COLOR_TEXT, hover_color="#2C2C35",
                         command=lambda u=url: self.load_playlist_songs(u)).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(container, text="✕", fg_color="transparent", text_color="#FF3333", width=30, command=lambda n=name: self.delete_playlist(n)).pack(side="right", padx=5)

    def delete_playlist(self, name):
        if name in self.mis_playlists:
            del self.mis_playlists[name]
            self.save_db(); self.refresh_playlists_ui()

    def get_ydl_opts(self, extra_opts=None):
        opts = {
            'quiet': True,
            'no_warnings': True,
            'ffmpeg_location': FFMPEG_PATH,
            'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        }
        if os.path.exists(DENO_PATH):
            opts['javascript_filter'] = f'deno:{DENO_PATH}'
        if extra_opts:
            opts.update(extra_opts)
        return opts

    def _get_songs_fast(self, url):
        try:
            opts = self.get_ydl_opts({'extract_flat': True, 'playlist_items': '1-25'})
            with yt_dlp.YoutubeDL(opts) as ydl:
                res = ydl.extract_info(url, download=False)
                self.playlist_data = res.get('entries', [res])
                self.is_shuffle = False # Reset shuffle al cargar nueva lista
                self.shuffle_btn.configure(fg_color="#23232D", text_color=COLOR_TEXT)
            self.after(0, self.draw_song_list)
            self.after(0, lambda: self.status_label.configure(text="READY", text_color=COLOR_MAIN))
        except: self.after(0, lambda: self.status_label.configure(text="FAILED", text_color="#FF3333"))

    def draw_song_list(self):
        for w in self.song_listbox.winfo_children(): w.destroy()
        for i, item in enumerate(self.playlist_data):
            t = item.get('title') or f"Track {i+1}"
            btn = ctk.CTkButton(self.song_listbox, text=f"[{i+1:02d}] {t[:50]}", fg_color="transparent", text_color=COLOR_TEXT, anchor="w", hover_color="#23232D")
            btn.configure(command=lambda idx=i: self.load_song(idx))
            btn.pack(fill="x", pady=1)

    def import_new_list(self):
        url = self.url_entry.get()
        if url:
            self.status_label.configure(text="ANALYZING...", text_color="white")
            threading.Thread(target=self._fast_import, args=(url,), daemon=True).start()

    def _fast_import(self, url):
        try:
            opts = self.get_ydl_opts({'extract_flat': True})
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                name = info.get('title', f"List {len(self.mis_playlists)+1}")
                self.mis_playlists[name] = url
                self.save_db(); self.after(0, self.refresh_playlists_ui); self.after(0, lambda: self.load_playlist_songs(url))
        except: self.after(0, lambda: self.status_label.configure(text="ERROR", text_color="#FF3333"))

    def load_playlist_songs(self, url):
        for w in self.song_listbox.winfo_children(): w.destroy()
        self.status_label.configure(text="LOADING...", text_color="white")
        threading.Thread(target=self._get_songs_fast, args=(url,), daemon=True).start()

    def load_song(self, index):
        if 0 <= index < len(self.playlist_data):
            self.current_index = index
            item = self.playlist_data[index]
            url = item.get('url') or item.get('webpage_url')
            self.title_label.configure(text="CONNECTING...")
            threading.Thread(target=self._play_stream, args=(url,), daemon=True).start()

    def _play_stream(self, url):
        try:
            # opts optimizados para video integrado
            opts = self.get_ydl_opts({'format': 'best[ext=mp4]/best'})
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                stream_url = info.get('url')
                
                m = self.player.get_media()
                if m: m.release()
                
                new_media = self.instance.media_new(stream_url)
                self.player.set_media(new_media)
                self.player.play()
                
                self.after(0, lambda: self.title_label.configure(text=info.get('title').upper()))
        except:
            self.after(0, lambda: self.title_label.configure(text="ERROR EN STREAM"))

    def update_timer(self):
        if self.player.is_playing() and not self.is_dragging:
            l, c = self.player.get_length(), self.player.get_time()
            if l > 0:
                self.progress_slider.set((c / l) * 1000)
                cur = time.strftime('%M:%S', time.gmtime(c / 1000))
                tot = time.strftime('%M:%S', time.gmtime(l / 1000))
                self.time_label.configure(text=f"{cur} / {tot}")
        self.after(500, self.update_timer)

    def seek_audio(self, v):
        if self.player.get_length() > 0: self.player.set_time(int((v/1000)*self.player.get_length()))
    def toggle_play(self): self.player.pause() if self.player.is_playing() else self.player.play()
    def stop_music(self): self.player.stop(); self.title_label.configure(text="STOPPED")
    def set_volume(self, v): self.player.audio_set_volume(int(v))
    def prev_song(self): self.load_song(max(0, self.current_index - 1))

    def setup_keyboard_controls(self):
        def on_p(k):
            try:
                if k == keyboard.Key.media_play_pause: self.toggle_play()
                elif k == keyboard.Key.media_next: self.next_song()
                elif k == keyboard.Key.media_previous: self.prev_song()
                elif k == keyboard.Key.media_stop: self.stop_music()
            except: pass
        threading.Thread(target=lambda: keyboard.Listener(on_press=on_p).start(), daemon=True).start()

if __name__ == "__main__":
    app = MusicPlayerIntegrated()
    app.mainloop()