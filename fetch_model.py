"""Fetch fixed MiniLM artifacts at release time, with immutable checksums."""
from pathlib import Path
from urllib.request import urlopen
import hashlib
base='https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/'
files={'tokenizer.json':'da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0',
       'onnx/model_quantized.onnx':'afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1'}
if __name__=='__main__':
    Path('weights').mkdir(exist_ok=True)
    for name,digest in files.items():
        target=Path('weights')/Path(name).name
        body=target.read_bytes() if target.exists() else urlopen(base+name,timeout=60).read()
        if hashlib.sha256(body).hexdigest()!=digest:raise ValueError('Unexpected model artifact')
        target.write_bytes(body)
