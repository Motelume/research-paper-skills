"""Local research register with append-only, optimistic checkpoints. No paper edits."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from decimal import Decimal, InvalidOperation


def require(test,msg):
    if not test:
        raise ValueError(msg)


def unique(pairs):
    obj={}
    for k,v in pairs:
        require(k not in obj,"duplicate JSON key: "+k)
        obj[k]=v
    return obj


def read(p):
    return json.loads(p.read_text("utf-8-sig"),object_pairs_hook=unique)


def dump(x):
    return json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):
            h.update(block)
    return h.hexdigest()


def local(root,name):
    rel=Path(name)
    require(bool(rel.parts) and not rel.drive and not rel.root and ":" not in name and ".." not in rel.parts,
            f"expected a relative project path: {name}")
    p=root
    for part in rel.parts:
        p=p/part
        require(not p.is_symlink() and not getattr(p,"is_junction",lambda:False)(),"link refused: "+name)
    require(p.resolve().is_relative_to(root),"outside project: "+name)
    return p


def store(p,data):
    """Publish a complete file in one operation; never replace another writer's checkpoint."""
    fd,temp=tempfile.mkstemp(dir=p.parent,prefix=".writing-")
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(dump(data).encode())
            f.flush()
            os.fsync(f.fileno())
        os.link(temp,p)
    finally:
        Path(temp).unlink(missing_ok=True)


def scan(root,paths):
    entries=[]
    skip={".git",".venv","node_modules","__pycache__",".paper-workflow","build",".env"}
    def consider(f):
        if not f.name.startswith(".") and f.suffix.lower() in {
          ".tex",".md",".bib",".cls",".sty",".pdf",".png",".svg",".csv",".json",".py",".m",
          ".cpp",".h",".yaml",".yml",".npz",".npy",".xlsx",".log",".txt",".toml",".mat",".parquet",".bag"}:
            p=local(root,f.relative_to(root).as_posix())
            entries.append([p.relative_to(root).as_posix(),p.stat().st_size])
    for name in paths:
        p=local(root,name) if name!="." else root
        require(p.exists(),"missing scope: "+name)
        if p.is_file():
            consider(p)
        else:
            def fail(e):
                raise e
            for base,dirs,files in os.walk(p,onerror=fail,followlinks=False):
                dirs[:]=[d for d in dirs if d not in skip and not d.startswith(".") and
                         not (Path(base)/d).is_symlink() and not getattr(Path(base)/d,"is_junction",lambda:False)()]
                for f in files:
                    consider(Path(base)/f)
    return {"paths_and_bytes":sorted(entries),"scope":paths}


def lock_value(root,record):
    p=local(root,record["file"])
    if not record.get("begin") and record["mode"]=="content":
        return fingerprint(p)
    text=p.read_text("utf-8-sig")
    if record.get("begin"):
        a,b=record["begin"],record["end"]
        require(a!=b and text.count(a)==1 and text.count(b)==1 and text.index(a)<text.index(b),"check lock anchors")
        text=text[text.index(a):text.index(b)+len(b)]
    if record["mode"]=="structure":
        values=[]
        for line in text.splitlines():
            line=re.split(r"(?<!\\)%",line)[0]
            for v in re.finditer(r"\\(?:part|chapter|(?:sub){0,2}section|paragraph|include|input)\*?\s*(?:\[[^\]]*\])?\s*\{[^{}]+\}|^#{1,6}\s+.+",line):
                values.append(v[0])
        require(values,"no literal headings; use content lock or an outline file")
        text=dump(values)
    return sha(text.encode())


def lookup(root,path,keys):
    require(isinstance(keys,list),"keys must be a JSON array")
    v=read(local(root,path))
    for key in keys:
        v=v[key]
    return v


def numeric(root,c):
    require(c["pattern"].count("{value}")==1,"one {value} required")
    v=lookup(root,c["result"],c["keys"])
    x=Decimal(str(v))
    dp=c["places"]
    require(x.is_finite() and isinstance(dp,int) and 0<=dp<=15 and abs(x.adjusted())<100,"invalid numeric check")
    expected=c["pattern"].replace("{value}",format(x,f".{dp}f"))
    text=local(root,c["target"]).read_text("utf-8-sig")
    return text.count(expected)==1


def assess(root,plan,old,locks):
    require(plan.get("version")==2 and isinstance(plan.get("claims"),list),"invalid plan schema")
    paths=set()
    index={}
    errors=[]
    pending=[]
    require(isinstance(plan["watch"],list) and isinstance(plan["scope"],str) and plan["scope"].strip(),"invalid scope/watch")
    for p in plan["watch"]:
        require(isinstance(p,str),"watch path must be text")
        paths.add(p)
    for c in plan["claims"]:
        cid=c["id"]
        require(isinstance(cid,str) and cid.strip() and cid not in index,"missing/duplicate claim ID")
        require(isinstance(c["text"],str) and c["text"].strip(),"missing claim text")
        require(c["status"] in ("verified","derived","hypothesis","pending","gap","conflict"),"unknown status")
        require(c["kind"] in ("hardware","observational","simulation","synthetic","theory","literature","plan","implementation"),"unknown kind")
        require(isinstance(c["sources"],dict) and all(isinstance(x,str) and x.strip() for x in c["sources"].values()),"supply nonempty locators")
        require(isinstance(c["targets"],dict) and all(isinstance(x,str) and x.strip() for x in c["targets"].values()),"supply target locators")
        if c["status"] in ("verified","derived"):
            require(c["sources"] and c["kind"]!="plan" and c.get("basis","").strip(),cid+": supporting sources and basis required")
        else:
            require(c.get("need","").strip(),cid+": state missing evidence or test")
            pending.append([cid,c["status"],c["need"]])
        deps=set(c["sources"])|set(c["targets"])
        for check in c.get("checks",[]):
            require(check["result"] in c["sources"] and check["target"] in c["targets"],cid+": unlinked comparison")
            try:
                if not numeric(root,check):
                    errors.append(["value_or_text_mismatch",cid])
            except (ValueError,InvalidOperation,OSError,KeyError,IndexError,TypeError) as e:
                errors.append(["numeric_check_incomplete",cid,str(e)])
        for link in c.get("links",[]):
            require(link["record"] in deps and link["file"] in deps,cid+": unlinked provenance")
            try:
                value=lookup(root,link["record"],link["keys"])
                if "file_keys" in link:
                    other=lookup(root,link["file"],link["file_keys"])
                    require(value is not None and other is not None,"null comparison")
                    match=type(value) is type(other) and value==other
                else:
                    match=value==fingerprint(local(root,link["file"]))
                if not match:
                    errors.append(["provenance_mismatch",cid,link["file"],link["keys"]])
            except (ValueError,OSError,KeyError,IndexError,TypeError) as e:
                errors.append(["link_incomplete",cid,str(e)])
        index[cid]=deps
        paths.update(deps)
    files={}
    for name in sorted(paths):
        p=local(root,name)
        if p.is_file():
            files[name]=fingerprint(p)
        else:
            errors.append(["missing",name])
    for lid,rec in locks.items():
        try:
            if lock_value(root,rec)!=rec["digest"]:
                errors.append(["locked_drift",lid])
        except (OSError,ValueError) as e:
            errors.append(["lock_unreadable",lid,str(e)])
    prior=old.get("files",{})
    changed=sorted(k for k in set(prior)|set(files) if prior.get(k)!=files.get(k))
    before={c["id"]:c for c in old.get("plan",{}).get("claims",[])}
    now={c["id"]:c for c in plan["claims"]}
    affected=sorted(cid for cid in set(before)|set(now)
                    if before.get(cid)!=now.get(cid) or index.get(cid,set()).intersection(changed))
    return files,dict(changed=changed,affected=affected,pending=pending,errors=errors,plan_changed=plan!=old.get("plan"))


def run(a):
    root=a.root.resolve(strict=True)
    require(root.is_dir(),"root must be a directory")
    if a.action=="scan":
        return scan(root,a.paths),0
    d=local(root,".paper-workflow/v2")
    path=local(root,".paper-workflow/v2/plan.json")
    if a.action=="init":
        require(a.scope.strip(),"empty scope")
        d.mkdir(parents=True,exist_ok=False)
        store(path,dict(version=2,scope=a.scope,venue="",watch=[],claims=[]))
        return {"created":str(path),"revision":0,"legacy_records":sorted(x.name for x in d.parent.iterdir() if x!=d)},0
    require(path.is_file(),"no register; inspect legacy locks before init")
    history=sorted(d.glob("rev-*.json"))
    rev=len(history)
    previous=""
    old={}
    for i,snap in enumerate(history,1):
        require(snap.name==f"rev-{i:06}.json","history gap")
        local(root,snap.relative_to(root).as_posix())
        item=read(snap)
        data=item["data"]
        require(data["revision"]==i and data["parent"]==previous and item["sha256"]==sha(dump(data).encode()),"damaged checkpoint "+snap.name)
        previous=item["sha256"]
        old=data
    plan=read(path)
    locks=old.get("locks",{}).copy()
    files,report=assess(root,plan,old,locks)
    summary=dict(revision=rev,scope=plan["scope"],venue=plan["venue"],last=old.get("note"),next=old.get("next"),
                 locks=locks,**report)
    if a.action=="resume":
        return summary,int(bool(report["errors"] or report["changed"] or report["plan_changed"]))
    require(a.base==rev,"stale --base; resume and reconcile")
    require(a.note.strip() and a.next.strip(),"note and next cannot be empty")
    event={"action":a.action}
    if a.action in ("lock","unlock"):
        require(a.user_ref.strip() and a.id.strip(),"record explicit user decision and stable ID")
        event.update(id=a.id,user_ref=a.user_ref)
        if a.action=="unlock":
            require(a.id in locks,"unknown lock")
            del locks[a.id]
        else:
            require(a.id not in locks,"existing lock")
            require(bool(a.begin)==bool(a.end),"both anchors required")
            info=dict(file=a.file,mode=a.mode,begin=a.begin,end=a.end,user_ref=a.user_ref)
            info["digest"]=lock_value(root,info)
            locks[a.id]=info
        files,report=assess(root,plan,old,locks)
    require(not report["errors"],"cannot checkpoint: "+str(report["errors"]))
    if rev and (report["changed"] or report["plan_changed"]):
        require(a.reviewed and a.reviewed.strip(),"review changes first and give --reviewed rationale")
    data=dict(revision=rev+1,parent=previous,at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
              plan=plan,locks=locks,files=files,note=a.note,next=a.next,event=event,reviewed=a.reviewed)
    store(d/f"rev-{rev+1:06}.json",dict(data=data,sha256=sha(dump(data).encode())))
    return dict(saved=rev+1,next=a.next,pending=report["pending"],locks=list(locks)),0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("scan").add_argument("paths",nargs="+")
    sub.add_parser("init").add_argument("--scope",required=True)
    sub.add_parser("resume")
    for action in ("save","lock","unlock"):
        s=sub.add_parser(action)
        s.add_argument("--base",type=int,required=True)
        s.add_argument("--note",required=True)
        s.add_argument("--next",required=True)
        s.add_argument("--reviewed")
        if action!="save":
            s.add_argument("--id",required=True)
            s.add_argument("--user-ref",required=True,help="reference to an actual user instruction; never infer")
        if action=="lock":
            s.add_argument("--file",required=True)
            s.add_argument("--mode",choices=("structure","content"),required=True)
            s.add_argument("--begin")
            s.add_argument("--end")
    try:
        out,code=run(p.parse_args())
    except (ValueError,OSError,KeyError,IndexError,TypeError,AttributeError,InvalidOperation) as e:
        out,code={"error":str(e)},2
    print(dump(out),end="")
    return code


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
