"""Independent research-impact proxy. Do not use these labels in training."""
from collect import fetch
from pathlib import Path
import json,time
from urllib.parse import urlencode
root=Path('../../work/impact')
root.mkdir(exist_ok=True)
for year in range(2017,2024):
    for term in ['artificial intelligence','neural networks','machine learning']:
        path=root/(str(year)+term+'.json')
        if path.exists():continue
        url='https://api.openalex.org/works?'+urlencode(dict(search=term,filter=f'publication_year:{year},type:article',per_page=200,sample=200,seed=45,select='id,title,cited_by_count'))
        try:
            data=json.loads(fetch(url,timeout=16))['results']
            path.write_text(json.dumps(data))
            print(path,len(data),flush=True)
        except Exception as e:print(e,flush=True)
        time.sleep(1)
