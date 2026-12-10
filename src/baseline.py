from .retrieval import K

def run(model,index,claim,instance_id):
    ranking=index.rank(claim)
    selected=[index.by_id[k] for k,_ in ranking[:K]]
    out,call=model.predict(claim,selected,instance_id)
    return out,{"ranking":ranking[:15],"calls":[call]}
