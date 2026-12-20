"""Minimal DeepSeek-OCR HTTP server for Google Colab (T4 / L4 / A100).

Run in a Google Colab GPU runtime:
    !pip install -q transformers==4.46.3 tokenizers==0.20.3 einops addict easydict fastapi uvicorn python-multipart
    !wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared

Then run this script and paste the printed https://*.trycloudflare.com URL into
DEEPSEEK_OCR_API_URL in your local .env file.
"""

import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import torch
import uvicorn
from fastapi import FastAPI, File, UploadFile
from transformers import AutoModel, AutoTokenizer

MODEL_NAME = "deepseek-ai/DeepSeek-OCR"

dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, trust_remote_code=True)
model = (
    AutoModel.from_pretrained(
        MODEL_NAME,
        _attn_implementation="eager",
        trust_remote_code=True,
        use_safetensors=True,
        torch_dtype=dtype,
        low_cpu_mem_usage=True,
    )
    .eval()
    .cuda()
)

app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ocr")
async def ocr_page(file: UploadFile = File(...)) -> dict[str, str]:
    data = await file.read()
    with tempfile.TemporaryDirectory() as tmp_dir:
        img_path = str(Path(tmp_dir) / "page.png")
        Path(img_path).write_bytes(data)
        res = model.infer(
            tokenizer,
            prompt="<image>\n<|grounding|>Convert the document to markdown. ",
            image_file=img_path,
            output_path=tmp_dir,
            base_size=1024,
            image_size=640,
            crop_mode=True,
            save_results=True,
            eval_mode=True,
        )
        text = res.strip() if isinstance(res, str) else ""
        if not text:
            mmd = Path(tmp_dir) / "result.mmd"
            if mmd.exists():
                text = mmd.read_text(encoding="utf-8").strip()
        return {"text": text}


def start_tunnel() -> None:
    proc = subprocess.Popen(
        ["cloudflared", "tunnel", "--url", "http://127.0.0.1:8000"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
        if match:
            print(f"\n>>> Set DEEPSEEK_OCR_API_URL={match.group(0)}\n", flush=True)


if __name__ == "__main__":
    threading.Thread(target=start_tunnel, daemon=True).start()
    threading.Thread(
        target=lambda: uvicorn.run(app, host="127.0.0.1", port=8000),
        daemon=True,
    ).start()
    print("Server running. Keep this cell running during your demo.", flush=True)
    threading.Event().wait()
