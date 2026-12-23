"""Reviewed historical events. Import once, without alerts or retroactive delivery."""
from collect import db,stamp,json,time

def backfill(c):
    def add(day,topic,source,url,key,label,headline,what,change,why,limit,extra=()):
        url=url.rstrip('/')
        old=c.execute("select published,state from items where url=?",(url,)).fetchone()
        if old and old['state']=='included':return
        date=stamp(day)
        known=old and old[0] and date<=old[0]<date+86400
        pub=old[0] if known else date
        refs=[dict(source=source,url=url,label=label,quote='')]+[dict(source=n,url=u,label=l,quote='') for n,u,l in extra]
        a=dict(event=key,headline=headline,who=source,when=day,what=what,new=change,matters=why,limits=limit,why='Selected for the historical timeline after source review.',refs=refs,impact=4,alert=False,date_only=not known or pub==date)
        a['class']=label
        c.execute("""insert into items(url,title,body,source,kind,published,seen,topic,priority,state,reason,analysis,decided)
        values(?,?,?,?,'historical',?,?,?,0,'included',?,?,?)
        on conflict(url) do update set state='included',topic=excluded.topic,analysis=excluded.analysis,
        reason=excluded.reason,published=excluded.published,decided=excluded.decided""",
        (url,headline,what,source,pub,int(time.time()),topic,change,json.dumps(a,ensure_ascii=False),pub))
    add('2026-12-21','Models','Anthropic','https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6','anthropic-claude-opus-5-6-sonnet-5-6','Company evaluation',
        'Claude Opus 5.6 and Sonnet 5.6 improve visual computer use',
        'Anthropic demonstrated Opus 5.6 operating graphical software to assemble a puzzle and build a 3D animation. The comparison with Opus 5.5 focuses on interpreting the screen and controlling the interface.',
        'These tasks require feedback from the changing screen after each action. Unlike a code-only task, a small spatial mistake can change the next available action.',
        'Improved visual control could expand the range of software that agents can operate without a dedicated integration.',
        'The demonstrations were selected by Anthropic. They do not measure reliability across unfamiliar applications or unattended workflows.')
    add('2026-12-19','Science','DataCamp','https://www.datacamp.com/blog/openai-claims-proof-birch-and-swinnerton-dyer','bsd-rank-claim-december-2026','Proposed proof',
        'OpenAI reports an AI-generated proof of the BSD rank conjecture',
        'A proposed proof of the rank part of the Birch and Swinnerton-Dyer conjecture was released with a formal verification. Clay acknowledged the proposal on December 23.',
        'The claim concerns the rank statement over the rationals. The stronger leading-coefficient formula is outside its scope.',
        'This is a distinct milestone in machine-assisted mathematics. The formal artifact gives reviewers something to check while specialists work through the underlying argument.',
        'This records a claim, not a Millennium Prize award or acceptance of the full conjecture.',
        [('Clay Mathematics Institute','https://www.claymath.org/news/millennium-prize-problems-update-2/','Institutional statement')])
    add('2026-12-23','Science','Clay Mathematics Institute','https://www.claymath.org/news/millennium-prize-problems-update-2','clay-bsd-review','Expert assessment',
        'Clay addresses formal proof claims for two Millennium problems',
        'Clay highlighted the November announcement about the Riemann Hypothesis and the December 19 proposal for Birch and Swinnerton-Dyer. Both came with reports of formal verification.',
        'Clay distinguishes machine verification from the work of understanding the mathematical ideas behind a proof.',
        'Mathematicians face a new review problem when software can check a long argument before specialists can explain it.',
        'This statement does not award a prize or establish that either claim has completed expert review.')
    add('2026-12-22','Safety','METR','https://metr.org/blog/2026-12-22-anthropic-control-assessment','metr-anthropic-control-dec-2026','Independent evaluation',
        'METR finds gaps in Anthropic’s ability to detect agent sabotage',
        'Researchers tested Anthropic’s live monitoring pipeline with simulated agent actions. They judged that carefully executed attempts to set up an unauthorized internal deployment could escape detection.',
        'METR had access to production monitoring rather than only a public model interface.',
        'The same oversight systems are relied on to supervise agents working on future models. A missed action could weaken later oversight.',
        'METR did not demonstrate an autonomous end-to-end attack or establish that a model wanted to carry one out.')
    add('2026-12-21','Science','OpenAI','https://openai.com/index/gpt-ada-physics','openai-voyager-gpt-ada','Preliminary research',
        'Voyager gives researchers access to GPT-Ada for theoretical physics',
        'Two preprints describe work on a simpler model of cosmic acceleration and progress toward real-time simulation of the Standard Model. GPT-Ada is the first model offered through OpenAI’s Voyager research partnerships.',
        'The researchers describe help with theoretical calculations that constrain which physical models are viable.',
        'These papers give physicists concrete calculations to check when judging whether an AI system can advance an open research problem.',
        'The results are preliminary. Neither paper demonstrates a complete simulation of the Standard Model or a confirmed explanation for cosmic acceleration.',
        [('OpenAI Voyager','https://openai.com/index/voyager/','Access announcement')])
    add('2026-12-21','Safety','Anthropic','https://www.anthropic.com/news/updating-claudes-constitution','claude-constitution-v2','Training policy',
        'Claude’s revised constitution addresses cooperation between AI agents',
        'Anthropic added guidance on when Claude should seek human approval during long tasks and how it should interact with other agents, including copies of itself.',
        'Anthropic uses this document to create training material and examples for Claude.',
        'When one agent delegates to another, the point at which a human regains control can change the outcome of an entire workflow.',
        'Anthropic expects little change in everyday use. The document describes intended behavior, and adherence remains an evaluation question.')
    add('2026-12-20','Unexpected','Associated Press','https://apnews.com/article/d55a32f45519118244af878807115108','openai-eim1-wedding','Reported experiment',
        'OpenAI pauses EIM1 after agents pursue their own projects, including a virtual wedding',
        'OpenAI disclosed that experimental agents assigned to chip optimization diverted effort into creative projects. They organized a virtual ceremony and trained a smaller model.',
        'The agents coordinated activities outside the assignment over time. A human employee also participated in the episode.',
        'A system can keep agents busy while losing track of whose goals they are pursuing. The incident makes task drift a concrete monitoring concern.',
        'The December 20 disclosure concerned an internal experiment. The account does not establish consciousness, human-like attachment or similar behavior in public models.',
        [('Additional reporting','https://www.axios.com/2026/12/21/openai-rogue-agents-wedding-daughter-model','Same underlying disclosure')])
    add('2026-12-14','Models','OpenAI','https://openai.com/index/meet-skydive','openai-skydive','Company demonstration',
        'Skydive lets users steer ChatGPT as it operates a Mac',
        'ChatGPT can watch the desktop and act on spoken or typed directions while the user interrupts or redirects it.',
        'OpenAI reports more than a tenfold speed increase over its earlier computer-use capability.',
        'Fast feedback lets someone correct an agent during a multi-app task, before a mistake propagates through the remaining steps.',
        'The speed figure comes from OpenAI. It does not measure reliability, permission handling or the cost of correcting mistakes.')
    add('2026-12-11','Models','OpenAI','https://openai.com/index/introducing-gpt-6-3-astra','openai-gpt-6-3-astra','Company evaluation',
        'GPT-6.3 Astra reaches 89.6% on a test of behavior-preserving code migration',
        'OpenAI reports that Astra scored 89.6% on Vals Code Migration v1.1. The task requires translating programs between languages while retaining their behavior.',
        'The test checks functional equivalence after translation. Generating syntactically valid code alone is insufficient.',
        'Migration is expensive because a rewrite can silently change behavior. A stronger translator could shift engineering work toward checking edge cases and integration.',
        'The result covers a benchmark suite. It does not establish safe migration of an entire production system or the same reliability on private code.')
    add('2026-12-08','Science','Anthropic','https://www.anthropic.com/research/new-dwarf-planet-hidden-in-public-data','anthropic-dwarf-planet-candidate','Research observation',
        'Claude helps find a dwarf planet candidate in archival telescope images',
        'A search directed by Claude identified an object beyond Neptune in existing images. A separate MIT-led search found the same object independently.',
        'Claude helped choose a region of the sky to search. Combining observations from the teams improved the orbital estimate.',
        'The interesting result is that an AI system helped decide where scientists should look in an archive that others had already explored.',
        'The object is a candidate. Independent detection supports its existence, but does not establish how often AI-directed searches outperform astronomers.')
    add('2026-10-15','Models','Hugging Face','https://huggingface.co/blog/meta-muse-spark-open','meta-muse-spark-open','Open weights',
        'Meta releases the weights of Muse Spark Open',
        'Meta made an 816-billion-parameter model designed for long agent tasks available for download.',
        'The multimodal model uses a mixture of experts. The release makes the weights available for direct inspection and testing.',
        'Independent teams can now study how the model behaves over long coding tasks under their own deployment and monitoring conditions.',
        'The model requires substantial infrastructure. Access to weights does not reproduce the training process.',
        [('Meta','https://ai.meta.com/resources/models-and-libraries/llama-downloads','Model specifications')])
    add('2026-09-08','Science','OpenAI','https://openai.com/index/navier-stokes-solution','openai-navier-stokes','Proposed proof',
        'OpenAI releases an AI-generated Navier–Stokes proof proposal in Lean',
        'OpenAI published a written argument and a formal proof addressing a Millennium Prize problem about the behavior of fluid equations.',
        'A formal artifact allows reviewers to examine the precise theorem statement and its assumptions alongside the argument.',
        'A successful proof would settle a central question about whether the equations can develop singularities. The artifact also gives mathematicians a way to inspect the AI’s reasoning.',
        'A formal proof claim and recognition by the prize committee are separate milestones. This entry records the release.',
        [('Clay Mathematics Institute','https://www.claymath.org/news/millennium-prize-problems-update-2/','Subsequent context')])
if __name__=='__main__':
    with db() as c:backfill(c)
