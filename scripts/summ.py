import csv,sys
r=list(csv.DictReader(open(sys.argv[1])))
for k in r[0].keys():
    try: print(k,[round(float(r[i][k]),3) for i in (0,len(r)//2,-1)])
    except Exception: pass
