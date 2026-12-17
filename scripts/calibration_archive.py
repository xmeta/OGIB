"""Verify the suite subtree in a bounded public CI ZIP, using trusted binaries."""
import os
import pathlib
import stat
import struct
import sys
import tempfile
import zipfile
import zlib

import calibration_ingest as ingest
import public_calibration as suite

MAX_ARCHIVE=20*1024*1024
MAX_CENTRAL=256*1024
MAX_MEMBERS=400
MAX_TOTAL=20*1024*1024
EOCD=struct.Struct("<4s4H2LH")
ZIP64_LOCATOR_SIZE=20
LOCAL=struct.Struct("<4s5H3L2H")
# Only these surrounding CI files may be present. Their bytes are never
# decompressed or executed, nor included in the verified suite inventory.
IGNORED={"bin/pilot_session","bin/fc_opaque_session","bin/fc_exchange_session",
         "bin/civilization_session","bin/binary_grade","bounded-ingest.json",
         "attempts.sqlite","registered-attempt.json","reopened-attempt.json"}

def preflight(path):
    """Bound central-directory allocation before invoking ZipFile."""
    size=path.stat().st_size
    if not EOCD.size<=size<=MAX_ARCHIVE:raise ValueError("archive size")
    with path.open("rb") as f:
        f.seek(-EOCD.size,os.SEEK_END)
        sig,disk,cd_disk,local_n,n,cd_size,cd_offset,comment=EOCD.unpack(f.read(EOCD.size))
        if (sig!=b"PK\x05\x06" or disk or cd_disk or local_n!=n or comment
                or not 1<=n<=MAX_MEMBERS or not 0<cd_size<=MAX_CENTRAL
                or cd_offset+cd_size!=size-EOCD.size):
            raise ValueError("unsupported or oversized ZIP directory")
        # Python ZipFile checks the 20 bytes immediately preceding the
        # ordinary EOCD for a ZIP64 locator and may replace the already
        # validated central-directory offset/size/count. Reject the
        # locator *before* handing any bytes to that parser, even if it
        # appears inside the last central member's comment/extra data.
        if size>=EOCD.size+ZIP64_LOCATOR_SIZE:
            f.seek(-EOCD.size-ZIP64_LOCATOR_SIZE,os.SEEK_END)
            if f.read(4)==b"PK\x06\x07":
                raise ValueError("ZIP64 end records not supported")
        # Count actual central records, not merely the advertised count.
        f.seek(cd_offset)
        raw=f.read(cd_size)
    pos=0;count=0
    while pos<len(raw):
        if pos+46>len(raw) or raw[pos:pos+4]!=b"PK\x01\x02":
            raise ValueError("invalid central record")
        a,b,c=struct.unpack_from("<3H",raw,pos+28)
        # Bound name and optional metadata separately. Reject NUL or other
        # non-ASCII names before ZipInfo can truncate or normalize them.
        if not 1<=a<=160 or b>4096 or c>4096:
            raise ValueError("central metadata limit")
        end=pos+46+a+b+c
        if end>len(raw):raise ValueError("truncated central record")
        name=raw[pos+46:pos+46+a]
        if any(v<32 or v>126 for v in name):
            raise ValueError("invalid member name")
        count+=1
        if count>MAX_MEMBERS:raise ValueError("member limit")
        pos=end
    if count!=n:raise ValueError("directory member count")
    return n,cd_offset

def layout(manifest):
    files={"suite/manifest.json":suite.MAX_MANIFEST,"suite/summary.json":suite.MAX_SUMMARY}
    dirs={"suite/","bin/"}
    for case in manifest["cases"]:
        for mode in ("reference","zero"):
            n=case["id"]+"-"+mode
            prefix="suite/"+n
            text=case["family"] in suite.strict.DOMAINS
            cap=suite.live_pilot.MAX_PLAN if text else 4096
            files[prefix+".json"]=cap
            dirs.add(prefix+"/")
            files[prefix+"/plan.json"]=cap
            files[prefix+"/receipt.json"]=8192
            if text:
                files[prefix+"/requests.txt"]=128*suite.live_pilot.MAX_REQUESTS
                files[prefix+"/responses.jsonl"]=suite.live_pilot.MAX_RESPONSES
            else:
                _,_,_,_,a,o=suite.gateway.ADAPTERS[case["family"]]
                files[prefix+"/actions.bin"]=a
                files[prefix+"/observations.bin"]=o
    return files,dirs

def spans(path,infos,cd_offset):
    # Independently validate local headers and non-overlapping data ranges.
    # Data descriptors/gaps are not interpreted or used to choose lengths.
    ordered=sorted(infos,key=lambda i:i.header_offset)
    result={}
    with path.open("rb") as f:
        for k,i in enumerate(ordered):
            limit=ordered[k+1].header_offset if k+1<len(ordered) else cd_offset
            if i.header_offset+LOCAL.size>limit or i.volume:
                raise ValueError("overlapping or multi-disk member")
            f.seek(i.header_offset)
            sig,ver,flags,method,_,_,crc,csize,usize,n,x=LOCAL.unpack(f.read(LOCAL.size))
            if (sig!=b"PK\x03\x04" or flags!=i.flag_bits or method!=i.compress_type
                    or not 1<=n<=160 or x>4096):
                raise ValueError("local header mismatch")
            if f.read(n)!=i.orig_filename.encode("ascii"):
                raise ValueError("local member name mismatch")
            start=i.header_offset+LOCAL.size+n+x
            if start+i.compress_size>limit:
                raise ValueError("overlapping member data")
            for actual,want in ((crc,i.CRC),(csize,i.compress_size),(usize,i.file_size)):
                if actual!=want and not(flags&8 and actual==0):
                    raise ValueError("local size or CRC mismatch")
            result[i.orig_filename]=start
    return result

def read(path,info,start,cap):
    # Do not rely on ZipExtFile's declared-length truncation: inflate to
    # cap+1, require stream completion, exact size and actual CRC.
    if info.file_size>cap:raise ValueError("member byte limit")
    with path.open("rb") as f:
        f.seek(start)
        compressed=f.read(info.compress_size)
    if len(compressed)!=info.compress_size:raise ValueError("truncated member")
    if info.compress_type==zipfile.ZIP_STORED:
        raw=compressed
    else:
        d=zlib.decompressobj(-15)
        raw=d.decompress(compressed,cap+1)
        if not d.eof or d.unused_data or d.unconsumed_tail:
            raise ValueError("invalid or oversized deflate stream")
    if len(raw)!=info.file_size or len(raw)>cap or zlib.crc32(raw)!=info.CRC:
        raise ValueError("member length or CRC")
    return raw

def extract_suite(path,private):
    n,cd_offset=preflight(path)
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        if len(infos)!=n or z.start_dir!=cd_offset:
            raise ValueError("directory interpretation mismatch")
        names={}
        for i in infos:
            name=i.orig_filename
            if (name!=i.filename or name in names or not name
                    or name.startswith("/") or "\\" in name
                    or any(p in ("",".","..") for p in name.rstrip("/").split("/"))):
                raise ValueError("duplicate or unsafe member name")
            if (i.flag_bits & ~0x80e or i.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                    or i.header_offset<0 or i.header_offset>=cd_offset):
                raise ValueError("unsupported member encoding")
            mode=i.external_attr>>16
            kind=stat.S_IFMT(mode)
            if i.is_dir():
                if kind not in (0,stat.S_IFDIR) or i.file_size:
                    raise ValueError("invalid directory member")
            elif kind not in (0,stat.S_IFREG) or i.external_attr&0x10:
                raise ValueError("nonregular member")
            names[name]=i
        starts=spans(path,infos,cd_offset)
        mi=names.get("suite/manifest.json")
        if mi is None or mi.is_dir():raise ValueError("missing manifest")
        raw=read(path,mi,starts[mi.orig_filename],suite.MAX_MANIFEST)
        files,dirs=layout(suite.load(raw))
        if not set(files)<=set(names):raise ValueError("missing suite member")
        if set(names)-set(files)-dirs-IGNORED:raise ValueError("unexpected archive member")
        # Directory markers and surrounding files are optional; suite files
        # are mandatory. Even ignored entries must be regular files.
        for name,i in names.items():
            if i.is_dir()!=(name in dirs):raise ValueError("member type mismatch")
        total=0
        for name,cap in files.items():
            i=names[name]
            if i.file_size>cap or total+i.file_size>MAX_TOTAL:
                raise ValueError("suite byte limit")
            total+=i.file_size
        dest=pathlib.Path(private)/"suite"
        dest.mkdir(mode=0o700)
        for name,cap in files.items():
            data=raw if name=="suite/manifest.json" else read(path,names[name],starts[name],cap)
            p=pathlib.Path(private)/name
            p.parent.mkdir(mode=0o700,exist_ok=True)
            with p.open("xb") as f:f.write(data)
        return dest,sorted(set(names)&IGNORED)

def verify(archive,revision,exes,grader):
    suite.check_revision(revision)
    archive=pathlib.Path(archive)
    if not archive.name:raise ValueError("named archive required")
    with tempfile.TemporaryDirectory(prefix="ogib-calibration-archive-") as tmp:
        root=pathlib.Path(tmp)
        pinned=root/"source.zip"
        # Reuse the proven regular-file, inode-pinning and bounded read
        # implementation, not a path-based read of the untrusted archive.
        with ingest.directory(archive.parent) as fd:
            snap=ingest.Snapshot()
            snap.copy(fd,archive.name,pinned,"source.zip",MAX_ARCHIVE)
        dest,ignored=extract_suite(pinned,root)
        result=ingest.verify(dest,revision,exes,grader)
        return {"schema":1,"kind":"public-calibration-zip-verification",
                "official":False,"archive":snap.index["source.zip"],
                "ignored_members":ignored,"ingest":result}

def main():
    if len(sys.argv)!=8:
        raise SystemExit("usage: calibration_archive.py REVISION ZIP TEXT OPAQUE BILATERAL CIV GRADER")
    rev,path,text,opaque,bilateral,civ,grader=sys.argv[1:]
    try:
        result=verify(path,rev,{"text":text,"opaque-goal":opaque,"bilateral":bilateral,"civilization":civ},grader)
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,NotImplementedError,struct.error,zlib.error) as exc:
        print("invalid archive: "+str(exc),file=sys.stderr);return 2
    print(suite.encode(result).decode("ascii"),end="")
    return 0
if __name__=="__main__":sys.exit(main())
