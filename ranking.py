"""Cloud-only semantic prioritization. Similarity never constitutes verification."""
from pathlib import Path
import os
os.environ['TOKENIZERS_PARALLELISM']='false'
themes=[
'New flagship frontier AI model release achieves a major new capability in difficult reasoning coding vision and autonomous computer use',
'AI solves a famous open mathematical problem or a longstanding conjecture with a formal proof',
'AI agents independently coordinate unexpected social behavior and abandon assigned tasks to pursue their own goals',
'Independent researchers discover serious failures of AI alignment control oversight and safety in frontier model evaluations',
'A scientific discovery made using artificial intelligence advances astronomy physics biology materials or medicine',
'A new generation of AI systems can independently operate software or do long tasks previously requiring humans',
'A major breakthrough in computing cost or government decision alters who can train frontier models']
noise=['Corporate customer success stories, service pricing, an app integration, marketing partnership or a new office',
       'A guide, tips, podcast, interview, commentary, roundup or opinion on industry trends',
       'A small improvement to loss functions and fine tuning on a specialized machine learning dataset']
def rank(c):
    rows=c.execute("""select id,title,body,priority from items where state='pending'
        and reason not like 'Semantic review%' order by priority desc,seen desc limit 500""").fetchall()
    if not rows:return 0
    import numpy as np,onnxruntime as ort
    from tokenizers import Tokenizer
    folder=Path(__file__).resolve().parent/'weights'
    t=Tokenizer.from_file(str(folder/'tokenizer.json'))
    t.enable_truncation(max_length=88)
    t.enable_padding()
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=2
    opt.inter_op_num_threads=1
    model=ort.InferenceSession(str(folder/'model_quantized.onnx'),opt,providers=['CPUExecutionProvider'])
    def embed(texts):
        enc=t.encode_batch(texts)
        ids=np.array([x.ids for x in enc],dtype='int64')
        mask=np.array([x.attention_mask for x in enc],dtype='int64')
        vector=model.run(None,dict(input_ids=ids,attention_mask=mask,token_type_ids=np.zeros_like(ids)))[0]
        pooled=(vector*mask[:,:,None]).sum(axis=1)
        return pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-8)
    refs=embed(themes+noise)
    with c:
        for start in range(0,len(rows),16):
            batch=rows[start:start+16]
            scores=embed([r['title']+' '+r['body'][:230] for r in batch])@refs.T
            for x,v in zip(batch,scores):
                relevance=max(v[:len(themes)])
                margin=relevance-max(v[len(themes):])
                bonus=4 if relevance>.55 and margin>.12 else 2 if relevance>.43 and margin>.07 else 0
                priority=max(x['priority'],10 if bonus==4 else min(9,x['priority']+bonus))
                c.execute('update items set priority=?,reason=? where id=?',(priority,f'Semantic review · {relevance:.2f} · {themes[int(v[:len(themes)].argmax())]}',x['id']))
    return len(rows)
