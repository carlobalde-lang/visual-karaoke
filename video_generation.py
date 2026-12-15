import os
import threading
import time
import queue
import subprocess
from pathlib import Path
import numpy as np
import soundfile as sf

from event_bus import event_bus
from live_config import live
from config import SAMPLE_RATE

def video_generation_thread(video_queue: queue.Queue, stop_event: threading.Event):
    """Background thread that records generated images and audio to a synced video file."""
    output_dir = Path("videos")
    output_dir.mkdir(exist_ok=True)
    
    current_song_id = None
    temp_dir = None
    frames = []          # List of (filepath, timestamp)
    audio_chunks = []    # List of np arrays
    recording = False
    
    def finish_video():
        nonlocal recording, temp_dir, frames, audio_chunks, current_song_id
        if not recording or not temp_dir:
            return
            
        print(f"[video] Finishing recording for song: {current_song_id}")
        recording = False
        
        if not frames:
            print("[video] No frames recorded.")
            _cleanup_temp(temp_dir)
            temp_dir = None
            return
            
        output_path = output_dir / f"video_{int(time.time())}.mp4"
        concat_file = temp_dir / "concat.txt"
        audio_file = temp_dir / "audio.wav"
        
        # Write concat file
        with open(concat_file, "w") as f:
            for i in range(len(frames)):
                fpath, ts = frames[i]
                if i < len(frames) - 1:
                    duration = max(0.01, frames[i+1][1] - ts)
                else:
                    duration = 0.1  # Last frame duration
                f.write(f"file '{fpath.name}'\n")
                f.write(f"duration {duration:.3f}\n")
            # ffmpeg concat demuxer bug: last file might be ignored without a repeat
            f.write(f"file '{frames[-1][0].name}'\n")
            
        # Write audio
        if audio_chunks:
            audio_data = np.concatenate(audio_chunks)
            sf.write(audio_file, audio_data, SAMPLE_RATE, subtype="PCM_16")
        
        # Run FFmpeg
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
        ]
        
        if audio_chunks:
            ffmpeg_cmd.extend(["-i", str(audio_file), "-c:a", "aac"])
            
        ffmpeg_cmd.extend([
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            str(output_path),
        ])
        
        try:
            print(f"[video] Running ffmpeg to create {output_path.name}")
            subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            print("[video] Video created at", output_path)
            event_bus.publish("video_finished", {"path": str(output_path)})
        except subprocess.CalledProcessError as e:
            print(f"[video] ffmpeg failed: {e}")
        except Exception as e:
            print(f"[video] unknown error: {e}")
        finally:
            _cleanup_temp(temp_dir)
            temp_dir = None
            frames = []
            audio_chunks = []
            current_song_id = None

    def _cleanup_temp(tdir):
        try:
            for f in tdir.iterdir():
                f.unlink()
            tdir.rmdir()
        except Exception:
            pass

    def start_video(song_id):
        nonlocal recording, temp_dir, frames, audio_chunks, current_song_id
        if recording:
            finish_video()
        current_song_id = song_id
        recording = True
        frames = []
        audio_chunks = []
        temp_dir = output_dir / f"tmp_{int(time.time())}"
        temp_dir.mkdir(parents=True, exist_ok=True)
        print(f"[video] Recording started for {song_id} to {temp_dir}")
        event_bus.publish("video_started", {"path": str(temp_dir)})
        
        # Flush old queue items
        while not video_queue.empty():
            try: video_queue.get_nowait()
            except queue.Empty: break

    while not stop_event.is_set():
        # Handle manual toggle off
        if not getattr(live, "video_enabled", False) and recording:
            finish_video()

        try:
            item = video_queue.get(timeout=0.2)
            item_type = item[0]
            
            if item_type == "frame":
                _, img, ts, song_id = item
            elif item_type == "audio":
                _, window, song_id = item
            else:
                continue
                
            if getattr(live, "video_enabled", False):
                if song_id and song_id != current_song_id:
                    start_video(song_id)
                    
                if recording and temp_dir:
                    if item_type == "frame":
                        fpath = temp_dir / f"frame_{len(frames):05d}.jpg"
                        img.save(fpath, format="JPEG", quality=85)
                        frames.append((fpath, ts))
                    elif item_type == "audio":
                        audio_chunks.append(window)
                        
        except queue.Empty:
            continue
        except Exception as e:
            print(f"[video] error processing queue item: {e}")

    # Shutdown
    if recording:
        finish_video()
