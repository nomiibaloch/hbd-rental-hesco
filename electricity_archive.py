import json
import logging
import streamlit as st
import pandas as pd
from psycopg.types.json import Jsonb

def archive_page(store, session, selected_project=None):
    st.subheader('Historical electricity archive')
    st.warning('Review-only archive. No rent or HESCO ledger postings are created. Combined units remain intact.')
    with store.connect() as c:
        store.actor(c,session,True)
        if not c.execute("SELECT to_regclass('hbd.electricity_archive') AS t").fetchone()['t']:
            st.info('Run migration_v33.sql first.'); return
        rows=c.execute('SELECT project, source_file, sheet, count(*) AS rows FROM hbd.electricity_archive GROUP BY 1,2,3 ORDER BY 1,2,3').fetchall()
    if selected_project is not None: rows=[r for r in rows if r["project"]==selected_project]
    if rows: st.dataframe(pd.DataFrame(rows),hide_index=True)
    upload=st.file_uploader('Upload prepared electricity_archive.json',type=['json'])
    if upload:
        try:
            data=json.loads(upload.getvalue())
            if not isinstance(data,list) or len(data)>50000 or not all(isinstance(r,dict) and {'key','project','file','sheet','row','cells','metadata','type'}<=r.keys() and r['project'] in ('Bond Street','President Apartments') and isinstance(r['row'],int) and isinstance(r['cells'],list) for r in data): raise ValueError('Invalid archive format')
            if len({r['key'] for r in data})!=len(data): raise ValueError('Duplicate source keys')
            st.write(f'{len(data)} source rows ready for archive review')
            st.dataframe(pd.DataFrame([{k:r[k] for k in ('project','sheet','row','type')} for r in data]),hide_index=True)
            confirm=st.checkbox('Confirm archive only; no accounting postings')
            if st.button('Import archive',disabled=not confirm):
                with store.connect() as c:
                    u=store.actor(c,session,True); n=0
                    for r in data:
                        old=c.execute('SELECT payload FROM hbd.electricity_archive WHERE source_key=%s',(r['key'],)).fetchone()
                        if old and old['payload']!=r: raise ValueError('Changed source row; review before replacement')
                        n+=c.execute('INSERT INTO hbd.electricity_archive(source_key,project,source_file,sheet,row_no,payload,imported_by) VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(r['key'],r['project'],r['file'],r['sheet'],r['row'],Jsonb(r),u['id'])).rowcount
                    store.log(c,u['id'],'Electricity archive imported',{'rows':n})
                st.success(f'{n} new source rows archived')
        except Exception as e:
            code = getattr(e, 'sqlstate', None) or 'N/A'
            st.error(f'Archive rejected: {type(e).__name__} (SQLSTATE: {code}). No successful import was confirmed.')
            logging.getLogger(__name__).error('Archive import failed: %s SQLSTATE=%s', type(e).__name__, code)
    if rows:
        options=[(r['project'],r['source_file'],r['sheet']) for r in rows]
        selected=st.selectbox('View source sheet',options,format_func=lambda x:' / '.join(x))
        with store.connect() as c:
            store.actor(c,session,True)
            result=c.execute('SELECT payload FROM hbd.electricity_archive WHERE project=%s AND source_file=%s AND sheet=%s ORDER BY row_no',selected).fetchall()
        st.dataframe(pd.DataFrame([{'Source row':r['payload']['row'],**{f'Column {i+1}':str(v) if v is not None else '' for i,v in enumerate(r['payload']['cells'])}} for r in result]),hide_index=True)
