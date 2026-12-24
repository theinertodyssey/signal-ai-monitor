"""Signal-1. Frozen MiniLM with trained editorial heads and a separate personal score."""
import json,re
from pathlib import Path
import numpy as np
def key(t):return re.sub(r'[^a-z0-9]','',t.lower())
def sigmoid(z):return 1/(1+np.exp(-np.clip(z,-30,30)))
def model(name):return json.loads(Path(__file__).with_name(name+'.json').read_text())
def predict(x,m):
    if 'hidden' in m:x=np.tanh(x@m['hidden']+m['offset'])
    return sigmoid(x@m['weights']+m['bias'])
def scores(x):
    old=predict(x,model('classifier'))
    new=predict(x,model('signal-1'))
    return old,new
def policy(old,new,mode):
    # In shadow mode keep production order unchanged.
    return new if mode=='active' else old
