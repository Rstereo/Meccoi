"""Maintain local Unity Addressables catalog entries when their bundles change."""
from pathlib import Path
import base64,struct,json,zlib

def signature(blob):
    import UnityPy
    archive=UnityPy.load(blob).file
    if not isinstance(archive,UnityPy.files.BundleFile) or not archive.files:
        raise ValueError('无法读取 Unity 资源包布局')
    checksum=0
    for member in archive.files.values():
        checksum=zlib.crc32(getattr(member,'reader',member).bytes,checksum)
    return checksum,len(blob)

def check(old,actual):
    if old!=actual:raise ValueError('资源目录与原始语言包不一致，未写入游戏。')

def binary(blob,changes):
    # Catalog v2: local internal ID, bundle hash, name and request options.
    data=bytearray(blob)
    if blob[:8]!=bytes.fromhex('4289e30d02000000'):raise ValueError('暂不支持此 Unity 二进制目录版本')
    for path,(before,after) in changes.items():
        target=path.replace('\\','/').encode()

        pos=blob.find(struct.pack('<II',*before))
        if pos<60 or blob.count(struct.pack('<II',*before))!=1:raise ValueError('无法唯一确认资源记录：'+path)
        hashptr,nameptr=struct.unpack_from('<II',blob,pos-8)
        if hashptr!=pos-60 or nameptr!=pos-40 or struct.unpack_from('<I',blob,nameptr-4)[0]!=32:
            raise ValueError('无法确认资源目录结构：'+path)
        if not blob[:hashptr].replace(b'\\',b'/').endswith(b'/'+target):
            raise ValueError('资源路径不匹配：'+path)
        struct.pack_into('<II',data,pos,*after)
    return bytes(data)

def text_catalog(blob,changes):
    doc=json.loads(blob.decode('utf-8-sig'))
    entries=bytearray(base64.b64decode(doc['m_EntryDataString']))
    extra=bytearray(base64.b64decode(doc['m_ExtraDataString']))
    count=struct.unpack_from('<I',entries)[0]
    if len(entries)!=4+count*28:raise ValueError('无法识别的 Unity JSON 资源目录版本')
    hit=set()
    for pos in range(4,len(entries),28):
        idx,_,_,_,off,_,_=struct.unpack_from('<7i',entries,pos)
        internal=doc['m_InternalIds'][idx].replace('\\','/')
        matches=[p for p in changes if internal.endswith('/'+p) or p==internal]
        if not matches:continue
        if len(matches)!=1 or off<0 or extra[off]!=7:raise ValueError('资源记录存在歧义：'+internal)
        key=matches[0];hit.add(key)
        start=off+2+extra[off+1]
        n=extra[start];start+=1
        if not extra[start:start+n].endswith(b'AssetBundleRequestOptions'):raise ValueError('未知目录对象')
        start+=n
        length=struct.unpack_from('<I',extra,start)[0]
        options=json.loads(extra[start+4:start+4+length].decode('utf-16-le'))
        before,after=changes[key]
        check((options['m_Crc'],options['m_BundleSize']),before)
        options['m_Crc'],options['m_BundleSize']=after
        payload=json.dumps(options,separators=(',',':'),ensure_ascii=False).encode('utf-16-le')
        # Append variable-length records, keeping all other existing offsets intact.
        struct.pack_into('<i',entries,pos+16,len(extra))
        record=bytes(extra[off:start])+struct.pack('<I',len(payload))+payload
        extra.extend(record)
    if hit!=set(changes):raise ValueError('目录中找不到对应的语言包：'+str(set(changes)-hit))
    doc['m_EntryDataString']=base64.b64encode(entries).decode()
    doc['m_ExtraDataString']=base64.b64encode(extra).decode()
    return json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()

def update(blob,fmt,changes):
    fn=binary if fmt=='.bin' else text_catalog
    result=fn(blob,changes)
    fn(result,{k:(after,after) for k,(_,after) in changes.items()})
    return result

