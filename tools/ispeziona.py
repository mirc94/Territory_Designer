import zipfile, io, os, csv
os.chdir('tmp')
for z in ['R02_21.zip','dati2023.zip']:
    print('=====',z,os.path.getsize(z))
    try: zf=zipfile.ZipFile(z)
    except Exception as e: print('NON ZIP',e,open(z,'rb').read(300)); continue
    for i in zf.infolist()[:80]: print(' ',i.filename,i.file_size)
    for i in zf.infolist():
        n=i.filename.lower()
        if n.endswith(('.csv','.txt')) and ('r02' in n or 'r03' in n or 'tracciato' in n or 'legenda' in n or len(zf.infolist())<6):
            data=zf.read(i).decode('latin-1')
            print('---',i.filename);print('\n'.join(data.splitlines()[:6])[:3000])
        if n.endswith('.zip') and ('r03' in n or 'r02' in n):
            inner=zipfile.ZipFile(io.BytesIO(zf.read(i)))
            print('--- inner',i.filename,[x.filename for x in inner.infolist()])
            for x in inner.infolist():
                if x.filename.lower().endswith(('.csv','.txt')):
                    print('---',x.filename);print('\n'.join(inner.read(x).decode('latin-1').splitlines()[:5])[:3000])
        if n.endswith('.dbf'):
            import shapefile
            zf.extractall('ex')
    for root,_,fs in os.walk('ex'):
        for f in fs:
            if f.endswith('.shp'):
                import shapefile
                r=shapefile.Reader(os.path.join(root,f));print('SHP',f,r.shapeType,len(r),r.bbox);print([fl[0] for fl in r.fields[1:]]);print(r.record(0))
                prj=os.path.join(root,f[:-4]+'.prj')
                if os.path.exists(prj):print(open(prj).read()[:300])
