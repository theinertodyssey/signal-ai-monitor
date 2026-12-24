"""Constrain provider responses to requested IDs. Evidence must resolve inside its own packet."""
def obj(properties):
    return dict(type='object',properties=properties,required=list(properties),additionalProperties=False)

def choice(values):
    return dict(type='string',enum=list(values))

def contract(name,ids):
    text={'type':'string'}
    defs={}
    if name=='decisions':
        row=choice('RSENPOD')
    elif name=='checks':
        row=obj(dict(publish={'type':'boolean'},reason=text))
    else:
        ref=obj({'record_id':{'type':'integer'},'passage_number':{'type':'integer'},'label':choice(['company-reported','preliminary','demonstration','independently verified','disputed'])})
        fields=dict.fromkeys('why event headline who when what new matters limits'.split(),text)
        fields.update(decision=choice(['include','exclude','hold','duplicate']),impact={'type':'integer'},evidence={'type':'array','items':ref},claim=obj(dict.fromkeys(('subject','test','protocol','result'),text)))
        fields['class']=choice(['unusual','preliminary','announcement','incremental','breakthrough','disputed','unverified'])
        row=obj(fields)
    defs['decision']=row
    schema=obj({name:obj({str(i):{'$ref':'#/$defs/decision'} for i in ids})})
    schema['$defs']=defs
    return {'type':'json_schema','json_schema':dict(name=name,strict=True,schema=schema)}
