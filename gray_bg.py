"""Replace a video's background with solid light gray.

Usage: .venv\\Scripts\\python.exe gray_bg.py input.mp4 output.mp4 [hex_color]
Needs ffmpeg on PATH. Uses rembg's human-segmentation model on the NVIDIA GPU (falls back to the CPU).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import onnxruntime
from PIL import Image
from rembg import new_session, remove


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    color = sys.argv[3] if len(sys.argv) > 3 else "#D9D9D9"
    rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))

    fps = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=r_frame_rate", "-of", "csv=p=0", str(src)], text=True).strip()

    # GPU: CUDA and cuDNN come from the nvidia-* pip packages in .venv; load their DLLs first.
    onnxruntime.preload_dlls()
    session = new_session("u2net_human_seg", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    print("providers:", session.inner_session.get_providers(), flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "in").mkdir()
        (t / "out").mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), str(t / "in" / "%05d.png")], check=True)
        frames = sorted((t / "in").glob("*.png"))
        for i, f in enumerate(frames, 1):
            cut = remove(Image.open(f), session=session, post_process_mask=True)
            bg = Image.new("RGBA", cut.size, rgb + (255,))
            Image.alpha_composite(bg, cut).convert("RGB").save(t / "out" / f.name)
            if i % 25 == 0 or i == len(frames):
                print(f"{i}/{len(frames)} frames", flush=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", fps, "-i", str(t / "out" / "%05d.png"),
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(dst)], check=True)
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
