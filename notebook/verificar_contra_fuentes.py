"""Recalcula salida.csv desde las fuentes del curso y la compara celda por celda.

Uso:  python verificar_contra_fuentes.py <carpeta sources del curso> [ruta de salida.csv]

La carpeta sources es la del zip del proyecto: AmesProperty.csv, scriptAmesDB.sql,
scriptDatos/*.sql y mongoCollections/*.json. No necesita conexión a Neon ni a Mongo:
carga los scripts SQL en SQLite en memoria y lee los JSON exportados de las colecciones.
"""
import sqlite3, re, json, os, pandas as pd, sys
S=sys.argv[1] if len(sys.argv)>1 else 'sources'
con=sqlite3.connect(':memory:')
ddl=open(f'{S}/scriptAmesDB.sql').read()
ddl=re.sub(r'CONSTRAINT fk_[\s\S]*?ON DELETE NO ACTION','',ddl)
ddl=re.sub(r',\s*\)',')',ddl)
con.executescript(ddl)
for t in ['typequality','mszoning','mssubclass','amesdbtemp','saleproperty','floordetail']:
    sql=open(f'{S}/scriptDatos/{t}.sql').read()
    ins=[l.replace('public.','').replace(', true,',', 1,').replace(', false,',', 0,').replace(', NULL,',', NULL,') for l in sql.splitlines() if l.startswith('INSERT')]
    con.executescript('\n'.join(ins))
q=lambda s: pd.read_sql(s,con)
ames=q('select * from amesdbtemp'); sale=q('select * from saleproperty'); floor=q('select * from floordetail')
tq=q('select * from typequality'); mz=q('select * from mszoning')
print('amesdbtemp',ames.shape,'sale',sale.shape,'floor',floor.shape)
prop=pd.read_csv(f'{S}/AmesProperty.csv',sep=';',dtype=str,keep_default_na=False)
print('csv',prop.shape)
out=pd.read_csv((sys.argv[2] if len(sys.argv)>2 else '../datos/salida.csv'),sep=';',dtype=str,keep_default_na=False)
o=out.set_index('PID')
errs={}
def cmp(col,expected):  # expected: Series indexed by PID str
    e=expected.reindex(o.index)
    d=(o[col]!=e)
    if d.any(): errs[col]=list(zip(o.index[d][:5],o[col][d][:5],e[d][:5]))+[('n',int(d.sum()))]
def s(x):
    if x is None or (isinstance(x,float) and pd.isna(x)): return None
    if isinstance(x,float) and x.is_integer(): x=int(x)
    return str(x)
fillt=lambda v: 'NA' if v in (None,'') else v
filln=lambda v: '0' if v in (None,'') else v
# CSV columns
P=prop.set_index('PID')
TRANS={'Neighborhood','Condition 1','Condition 2','Lot Shape'}
for c in prop.columns:
    if c=='PID' or c not in o.columns: continue
    if c in TRANS:
        m=pd.DataFrame({'src':P[c],'out':o[c].reindex(P.index)})
        g=m.groupby('src')['out'].nunique()
        if (g>1).any(): errs[c]=('inconsistent',g[g>1].to_dict())
        print(c,'mapping:',dict(m.drop_duplicates().values.tolist()) if c!='Neighborhood' else m.drop_duplicates().shape)
        continue
    if c=='Year Remod/Add':
        exp=P.apply(lambda r: r['Year Remod/Add'] if r['Year Remod/Add']!='' else r['Year Built'],axis=1)
    else:
        isnum=all(re.fullmatch(r'-?\d+(\.\d+)?',v) for v in P[c] if v!='')
        exp=P[c].map(lambda v: filln(v) if isnum else fillt(v))
        exp=exp.map(lambda v: str(int(float(v))) if re.fullmatch(r'-?\d+\.0',v) else v)
    cmp(c,exp)
# amesdbtemp
A=ames.copy(); A['pid']=A['pid'].astype(str); A=A.set_index('pid')
qmap=dict(zip(tq.id,tq.code)); zmap=dict(zip(mz.id,mz.code))
names={'foundation':'Foundation','heating':'Heating','electrical':'Electrical','functional':'Functional','fireplaces':'Fireplaces','fence':'Fence'}
for c in A.columns:
    oc=names.get(c,c)
    if c in ['Exter Cond','Exter Qual','Heating QC','Kitchen Qual']: exp=A[c].map(lambda v: qmap.get(v,'NA'))
    elif c=='MS Zoning': exp=A[c].map(lambda v: zmap.get(v,'NA'))
    elif c=='Central Air': exp=A[c].map(lambda v: 'Y' if v==1 else 'N')
    elif pd.api.types.is_string_dtype(A[c]) or A[c].dtype==object: exp=A[c].map(lambda v: fillt(s(v)))
    else: exp=A[c].map(lambda v: filln(s(v)))
    if oc not in o.columns: print('missing col',oc); continue
    cmp(oc,exp)
exp=(A['1st Flr SF']+A['2nd Flr SF']+A['Low Qual Fin SF']).map(s); cmp('Gr Liv Area',exp)
# sale
Sd=sale.copy(); Sd['pid']=Sd['pid'].astype(str); Sd=Sd.set_index('pid'); dt=pd.to_datetime(Sd['Sale Date'])
cmp('Mo Sold',dt.dt.month.astype(str)); cmp('Yr Sold',dt.dt.year.astype(str))
cmp('Sale Type',Sd['Sale Type']); cmp('Sale Condition',Sd['Sale Condition']); cmp('SalePrice',Sd['saleprice'].astype(str))
# floor
F=floor.groupby('pid')[['Full Bath','Half Bath','bedrooms']].sum(); F.index=F.index.astype(str)
cmp('Full Bath',F['Full Bath'].reindex(o.index).fillna(0).astype(int).astype(str))
cmp('Half Bath',F['Half Bath'].reindex(o.index).fillna(0).astype(int).astype(str))
cmp('Bedroom AbvGr',F['bedrooms'].reindex(o.index).fillna(0).astype(int).astype(str))
# mongo
def load(c):
    docs=json.load(open(f'{S}/mongoCollections/test.{c}.json'))
    rows=[]
    for d in docs:
        r={k:(v['$numberLong'] if isinstance(v,dict) and '$numberLong' in v else v) for k,v in d.items() if k!='_id'}
        rows.append(r)
    df=pd.DataFrame(rows); df['PID']=df['PID'].astype(str); return df.set_index('PID')
for c in ['garage','pool','bsmt','misc']:
    M=load(c)
    for col in M.columns:
        if col not in o.columns: print(c,'extra field',col); continue
        isnum=all(re.fullmatch(r'-?\d+(\.\d+)?',str(v)) for v in M[col].dropna() if str(v)!='')
        exp=M[col].reindex(o.index).map(lambda v: (filln if isnum else fillt)(None if pd.isna(v) else s(v)))
        exp=exp.map(lambda v: str(int(float(v))) if re.fullmatch(r'-?\d+\.0',v) else v)
        cmp(col,exp)
print('Diferencias contra las fuentes:',json.dumps(errs,indent=1,default=str) if errs else 'ninguna')
