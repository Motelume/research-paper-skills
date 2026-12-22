"""Offline regression suite. Only use the reviewed suite and the synthetic inputs shipped here."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess as sp
import sys

base=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--skills",type=Path,required=True)
p.add_argument("--out",type=Path,required=True,help="new output directory")
a=p.parse_args()
suite=a.skills.resolve(strict=True)
result=a.out.resolve()
for source in (suite, (base/"cases").resolve()):
    if result.is_relative_to(source):
        p.error("--out must be outside the skill tree and test inputs")
result.mkdir(parents=True,exist_ok=False)
os.chdir(result)
os.environ["MPLCONFIGDIR"]=str(result/"mpl-config")
shutil.copytree(base/"cases","cases")
records=[]
Path("logs").mkdir()
tools={name:suite/("assignment-paper-"+skill)/"scripts"/(name+".py")
       for name,skill in [("paper","workflow"),("paired","workflow"),("plot","figure-generation"),
                          ("refs","literature"),("texcheck","quality")]}
def write(path,txt):
    Path(path).write_text(txt,encoding="utf8")
def get(path):
    return Path(path).read_text(encoding="utf-8-sig")
def dump(path,x):
    write(path,json.dumps(x,indent=2,ensure_ascii=False)+"\n")
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def files(root):
    return {p.relative_to(root).as_posix():sha(p) for p in Path(root).rglob("*") if p.is_file()}
def record(label,success,details):
    records.append(dict(test=label,ok=bool(success),**details))
    print("PASS" if success else "FAIL",label,flush=True)
    dump("results.json",records)
def test(name,tool,args,code,expect):
    cmd=[sys.executable,"-I","-B",str(tools[tool]),*map(str,args)]
    r=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE,timeout=320)
    log="logs/"+name
    Path(log+".json").write_bytes(r.stdout)
    if r.stderr:
        Path(log+".stderr.txt").write_bytes(r.stderr)
    try:
        j=json.loads(r.stdout)
        ok=(r.returncode==code and expect(j))
    except Exception:
        ok=False
        j={}
    record(name,ok,dict(tool=tool,args=list(map(str,args)),exit=r.returncode,expected=code,output=log+".json"))
    return j

def contains(j,group,key):
    return any(x[0]==key for x in j[group])
def error(j):
    return bool(j.get("error") or j.get("incomplete"))
def textcase(s):
    return lambda j:s in str(j)
def bibstatus(s,detail=None):
    return lambda j:j["entries"][0]["status"]==s and j["entries"][0]["support"]=="not_assessed" and (not detail or detail in j["entries"][0]["details"])

def skill_dirs():
    return sorted({p.parent.parent for p in tools.values()})
def suite_files():
    return {d.name+"/"+k:v for d in skill_dirs() for k,v in files(d).items()}

source_hash=files(base/"cases")
dump("runtime.json",dict(python=sys.version,system=platform.platform(),suite=suite_files(),inputs=source_hash))
flawed="cases/flawed/"
trials=flawed+"trials.csv"
correct="cases/ai/refs.bib"
cache=["--cache","cases/live.json"]
test("wrong-year","refs",["check",flawed+"refs.bib",*cache],1,bibstatus("conflict","year"))
test("correct-metadata","refs",["check",correct,*cache],0,bibstatus("metadata_match"))
test("offline-default","refs",["check",correct],1,lambda j:j["online_attempts"]==0 and bibstatus("unverified")(j))
b=get(correct)
for name,find,change,status,detail in [
    ("wrong-author","Kalman","Fiction","conflict","authors"),
    ("wrong-title","New Approach","Reversed Result","conflict","title"),
    ("wrong-venue","Basic Engineering","Robotics","conflict","venue"),
    ("no-doi",", doi={10.1115/1.3662552}","","no_doi",None),
    ("missing-author","author=","editor=","manual","review:authors"),
    ("wrong-id","1.3662552","1.3662553","unverified",None),
    ("nested","New Approach","{New} Approach","metadata_match",None),
    ("bad-format","10.1115/1.3662552","abc","manual",None)]:
    write(name+".bib",b.replace(find,change))
    test(name,"refs",["check",name+".bib",*cache],int(status!="metadata_match"),bibstatus(status,detail))
write("dup.bib",b+"\n"+b)
test("duplicate-entry","refs",["check","dup.bib",*cache],1,lambda j:len(j["flags"])==2)
write("unbalanced.bib",b.strip()[:-1])
test("unbalanced-bib","refs",["check","unbalanced.bib"],2,error)
badcache=json.loads(get("cases/live.json"))
badcache["records"]["10.1115/1.3662552"]["doi"]="10.1115/1.3662553"
dump("wrong-cache.json",badcache)
test("miskeyed-record","refs",["check",correct,"--cache","wrong-cache.json"],1,bibstatus("conflict","doi"))

opts=["--key","pair","--x","base_mm","--y","variant_mm","--unit","mm","--kind","synthetic"]
pair=lambda j:j["n"]==4 and j["mean_baseline"]=="12" and j["mean_variant"]=="10" and j["delta_variant_minus_baseline"]=="-2" and j["higher"]==1 and abs(float(j["relative_change_pct"])+100/6)<1e-10
r=test("pair-values","paired",[trials,trials,*opts],0,pair)
dump("summary.json",r)
write("shuffled.csv","pair,variant_mm\n3,13\n2,10\n4,10\n1,7\n")
test("pair-by-id","paired",[trials,"shuffled.csv",*opts],0,pair)
for case,find,change in [("duplicate-id","4,15","2,15"),("unequal-key-set","4,15","6,15"),
                         ("nonfinite","4,15,10","4,15,NaN"),("missing-value","4,15,10","4,15,")]:
    write(case+".csv",get(trials).replace(find,change))
    test(case,"paired",[trials,case+".csv",*opts],2,error)
write("zero.csv","pair,base_mm,variant_mm\n1,0,3\n")
test("zero-denominator","paired",["zero.csv","zero.csv",*opts],0,lambda j:j["relative_change_pct"] is None)

Path("state").mkdir()
shutil.copyfile(trials,"state/input.csv")
shutil.copyfile("summary.json","state/summary.json")
intro="\\section{Method}\nLocked text\n"
body="\\section{Results}\nVariant mean: 10.0 mm\n"
write("state/paper.tex",intro+body)
def state(name,args,code,fn):
    return test(name,"paper",["--root","state",*args],code,fn)
state("scan-scope",["scan","input.csv"],0,lambda j:len(j["paths_and_bytes"])==1)
state("reject-parent",["scan","../cases"],2,error)
state("init",["init","--scope","synthetic fixture"],0,lambda j:j["revision"]==0)
state("refuse-reinit",["init","--scope","again"],2,error)
reg=Path("state/.paper-workflow/v2")
plan=reg/"plan.json"
m=json.loads(get(plan))
m["claims"]=[dict(id="C1",text="Variant mean 10.0 mm",status="verified",kind="synthetic",
    sources={"input.csv":"rows 2-5","summary.json":"mean_variant"},basis="recalculated all four values",
    targets={"paper.tex":"Results"},checks=[dict(result="summary.json",keys=["mean_variant"],places=1,
    target="paper.tex",pattern="Variant mean: {value} mm")]),
    dict(id="C2",text="No hardware data",status="gap",kind="hardware",sources={},targets={},need="device logs")]
dump(plan,m)
def event(n,act="save",review=False):
    return [act,"--base",str(n),"--note","fictional test","--next","check discussion"]+(["--reviewed","checked fixture diff"] if review else [])
def decision():
    return ["--id","L1","--user-ref","FICTIONAL INSTRUCTION test only"]
state("save",event(0),0,lambda j:j["saved"]==1 and j["pending"][0][0]=="C2")
state("stale-writer",event(0),2,textcase("stale"))
state("restore",["resume"],0,lambda j:j["revision"]==1 and j["next"]=="check discussion" and not j["changed"])
state("lock-content",event(1,"lock")+decision()+["--mode","content","--file","paper.tex","--begin","\\section{Method}","--end","Locked text"],0,lambda j:"L1" in j["locks"])
write("state/paper.tex",intro+body+"extra\n")
state("outside-lock",["resume"],1,lambda j:j["affected"]==["C1"] and not j["errors"])
write("state/paper.tex",intro.replace("Locked text","Edited Locked text")+body)
state("lock-drift",["resume"],1,lambda j:contains(j,"errors","locked_drift"))
state("cannot-rebaseline-lock",event(2,review=True),2,textcase("locked_drift"))
write("state/paper.tex",intro+body.replace("10.0","10.1"))
state("paper-value-drift",["resume"],1,lambda j:contains(j,"errors","value_or_text_mismatch"))
write("state/paper.tex",intro+body)
write("state/input.csv",get(trials).replace("4,15","4,25"))
state("raw-drift",["resume"],1,lambda j:j["changed"]==["input.csv"] and j["affected"]==["C1"])
state("no-blind-save",event(2),2,textcase("review changes"))
shutil.copyfile(trials,"state/input.csv")
state("unlock",event(2,"unlock")+decision(),0,lambda j:not j["locks"])
state("lock-structure",event(3,"lock")+decision()+["--mode","structure","--file","paper.tex"],0,lambda j:j["saved"]==4)
write("state/paper.tex",intro.replace("Method","Approach")+body)
state("heading-drift",["resume"],1,lambda j:contains(j,"errors","locked_drift"))
write("state/paper.tex",intro+body)
m["claims"][0]["sources"]={}
dump(plan,m)
state("unsupported-fact",["resume"],2,textcase("supporting sources"))
m["claims"][0]["sources"]={"input.csv":"rows 2-5","summary.json":"mean_variant"}
dump(plan,m)
write(reg/".writing-test","unfinished")
state("ignore-unpublished",["resume"],0,lambda j:j["revision"]==4)
snap=reg/"rev-000002.json"
orig=get(snap)
write(snap,orig.replace("fictional test","tampered"))
state("damaged-history",["resume"],2,textcase("damaged checkpoint"))
write(snap,orig)
state("recovery-from-copy",["resume"],0,lambda j:j["revision"]==4)


plot=["--kind","synthetic","--mode","paired","--x","pair","--y","base_mm","variant_mm",
      "--labels","Baseline","Variant","--xlabel","Scenario ID","--ylabel","Terminal error (mm)","--width-mm","84"]
def plotargs(csv,name):
    return [csv,*plot,"--out",name]
def plotok(j):
    return j["input_sha256"]==sha(trials) and j["rows"]==4 and j["range"]["variant_mm"]==[7,13] and j["settings"]["kind"]=="synthetic"
test("paired-plot","plot",plotargs(trials,"plot1"),0,plotok)
test("redraw","plot",plotargs(trials,"plot2"),0,plotok)
test("no-plot-overwrite","plot",plotargs(trials,"plot1"),2,error)
test("nan-plot","plot",plotargs("nonfinite.csv","nan"),2,error)
test("duplicate-plot-id","plot",plotargs("duplicate-id.csv","bad-ids"),2,error)
test("missing-font","plot",plotargs(trials,"bad-font")+["--font","Fixture Missing Font 99999"],2,error)
test("missing-glyph","plot",plotargs(trials,"bad-glyph")+["--xlabel","Scenario \U0010fffd"],2,error)
unsorted=plotargs(trials,"curve")
unsorted[unsorted.index("paired")]="line"
write("descending.csv",get(trials).replace("4,15","0,15"))
test("unordered-line","plot",["descending.csv",*unsorted[1:]],2,error)
write("synthetic-time.csv","time_s,base_mm,variant_mm\n0,1,1\n1,3,1.5\n2,4,2\n3,5,3\n")
timed=[{"pair":"time_s","Scenario ID":"Time (s)","Terminal error (mm)":"Displacement (mm)"}.get(x,x) for x in unsorted]
curve=test("line-plot","plot",["synthetic-time.csv",*timed[1:]],0,lambda j:j["rows"]==4)
record("coincident-markers",curve.get("coincident_locations")==1 and bool(curve.get("review")) and
       not json.loads(get("plot1/manifest.json"))["review"],dict(shared=curve.get("coincident_locations")))
points=plotargs(trials,"dots")
points[points.index("paired")]="points"
test("points-plot","plot",points,0,lambda j:j["rows"]==4)
if Path("plot1/figure.pdf").exists() and Path("plot2/figure.pdf").exists():
    record("same-image",all(sha("plot1/"+k)==sha("plot2/"+k) for k in ["figure.pdf","preview.png","gray.png"]),{})
    from pypdf import PdfReader
    doc=PdfReader("plot1/figure.pdf")
    pg=doc.pages[0]
    width=float(pg.mediabox.width)*25.4/72
    text=pg.extract_text()
    record("vector-width-labels",abs(width-84)<0.01 and len(pg.images)==0 and "SYNTHETIC" in text and
           "Baseline" in text and "Variant" in text and "mm" in text,dict(mm=width,images=len(pg.images),text=text))
    Path("cases/robot/art").mkdir()
    shutil.copyfile("plot1/figure.pdf","cases/robot/art/figure.pdf")

def tex(name,src,opts,code,fn):
    return test(name,"texcheck",[src,*opts],code,fn)
def err(tag):
    return lambda j:contains(j,"errors",tag)
def compile_opt(d,engine="pdflatex"):
    return ["--trusted","--out",d,"--engine",engine,"--render"]
def built(j):
    return j["build"]=="compiled" and j["pdf"]["pages"]==1 and all(x["returncode"]==0 for x in j["commands"]) and not j["errors"]
tex("bad-xref",flawed+"main.tex",[],1,err("undefined_ref"))
tex("class-rule",flawed+"main.tex",["--expect-class","IEEEtran"],1,err("class_mismatch"))
tex("no-unreviewed-build",flawed+"main.tex",["--out","untrusted"],2,error)
tex("fresh-build-only",flawed+"main.tex",["--trusted","--out","cases"],2,error)
write("broken.tex",r"""\documentclass{article}
\begin{document}
\label{a}\label{a}
\includegraphics{missing}
\citep[see][p. 3]{real,absent}
\input{omitted}
\end{document}
""")
tex("static-defects","broken.tex",[],1,lambda j:all(err(tag)(j) for tag in
    ["duplicate_label","undefined_cite","missing_figure","missing_source"]))
write("comments.tex",r"""\documentclass{article}
\begin{document}
Ignore \% here. % \ref{notreal}
\begin{verbatim}
\cite{absent}
\end{verbatim}
\end{document}
""")
tex("ignore-comments","comments.tex",[],0,lambda j:not j["cited"] and not j["errors"])
write("unsafe.tex",r"\input{../private.tex}")
tex("outside-tree","unsafe.tex",[],2,error)
write("blocked.tex",r"\directlua{ }")
tex("executable-markup","blocked.tex",["--trusted","--out","blocked"],2,error)
write("cases/control/main.blg","ERROR - FICTIONAL STALE LOG\n")
write("cases/control/main.log","LaTeX Warning: Reference X undefined\n")
tex("bad-but-compiles",flawed+"main.tex",[*compile_opt("bad-pdf"),"--anonymous","--forbid","Team Blue","--page-limit","2"],
    1,lambda j:j["build"]=="compiled" and j["pdf"]["pages"]==1 and
    all(err(e)(j) for e in ["undefined_ref","identity_page","final_log"]) and not j["review"])
for case,engine,cls,bib in [("robot","pdflatex","IEEEtran",None),("control","lualatex","article",None),
                            ("ai","xelatex","article","biber")]:
    tex(case+"-build","cases/"+case+"/main.tex",[*compile_opt(case+"-pdf",engine),"--expect-class",cls,"--page-limit","1"],
        0,lambda j:built(j) and not any("warning/error" in x[1] for x in j["review"]) and
        (bib is None or bib in [cmd["command"][0] for cmd in j["commands"]]))
write("two.tex",r"\documentclass{article}\begin{document}A\newpage B\end{document}")
tex("page-limit","two.tex",["--trusted","--out","two-pdf","--page-limit","1"],1,err("page_limit"))
write("fail.tex",r"\documentclass{article}\begin{document}\IntentionalFixtureError\end{document}")
tex("fail-compile","fail.tex",["--trusted","--out","fail-pdf"],1,lambda j:j["build"]=="failed" and err("command_failed")(j))
# Connect material hashes and effective parameters to the paper.
write("state/config.json",'{"controller":{"period_ms":10}}')
write("state/run.json",'{"period_ms":10}')
c=m["claims"][0]
c["sources"].update({"config.json":"controller.period_ms","run.json":"period_ms"})
c["links"]=[dict(record="summary.json",keys=["variant","sha256"],file="input.csv"),
            dict(record="config.json",keys=["controller","period_ms"],file="run.json",file_keys=["period_ms"])]
dump(plan,m)
state("linked-run",event(4,review=True),0,lambda j:j["saved"]==5)
write("state/run.json",'{"period_ms":20}')
state("run-parameter-mismatch",["resume"],1,lambda j:contains(j,"errors","provenance_mismatch") and j["affected"]==["C1"])
write("state/run.json",'{"period_ms":10}')
write("state/input.csv",get(trials).replace("4,15","4,25"))
state("stale-result",event(5,review=True),2,textcase("provenance_mismatch"))
shutil.copyfile(trials,"state/input.csv")
state("linked-restored",["resume"],0,lambda j:j["revision"]==5 and not j["errors"])
# Two writers race to publish the same revision. At most one may win.
cmd=[sys.executable,"-I","-B",str(tools["paper"]),"--root","state",*event(5)]
writers=[sp.Popen(cmd,stdout=sp.PIPE,stderr=sp.PIPE) for _ in range(2)]
outputs=[w.communicate(timeout=30) for w in writers]
record("concurrent-publication",sorted(w.returncode for w in writers)==[0,2],dict(messages=[json.loads(v[0]) for v in outputs]))
state("after-concurrency",["resume"],0,lambda j:j["revision"]==6 and not j["errors"])
# The normalizer must not convert a cached notice or unknown provenance into a clean pass.
for k,v in [("notices",["fixture-notice"]),("checked_utc","")]:
    fixture=json.loads(get("cases/live.json"))
    fixture["records"]["10.1115/1.3662552"][k]=v
    dump("test-"+k+".json",fixture)
    test("review-"+k,"refs",["check",correct,"--cache","test-"+k+".json"],1,bibstatus("manual"))
# Case-specific layout guard for the short IEEEtran fixture only.
from PIL import Image
def column_check(path):
    with Image.open(path) as img:
        gray=img.convert("L")
        w,h=gray.size
        def ink(box):
            return sum(gray.crop(tuple(round(u) for u in box)).histogram()[:150])
        left=ink((w*.06,h*.16,w*.49,h*.6))
        right=ink((w*.51,h*.16,w*.94,h*.6))
    return left,right
if Path("robot-pdf/preview-1.png").is_file():
    left,right=column_check("robot-pdf/preview-1.png")
    record("robot-both-columns",min(left,right)>4500,dict(left_dark_pixels=left,right_dark_pixels=right))
else:
    record("robot-both-columns",False,dict(reason="no render"))
# Fail on links, invalid skill names or obsolete routing language.
import re
import yaml
for d in skill_dirs():
    content=(d/"SKILL.md").read_text("utf-8")
    header=yaml.safe_load(content.split("---",2)[1])
    ui=yaml.safe_load((d/"agents/openai.yaml").read_text("utf-8"))["interface"]
    linked=[]
    for md in d.rglob("*.md"):
        txt=md.read_text("utf8")
        linked.extend((md.parent/k) for k in re.findall(r"\]\((?!http)([^)]+)\)",txt))
    ok=(header["name"]==d.name and "$"+d.name in ui["default_prompt"] and
        25<=len(ui["short_description"])<=64 and all(k.is_file() for k in linked) and
        all(k in [p.resolve() for p in linked] for k in (d/"references").glob("*.md")) and
        not any(re.search("数学建模|赛题|比赛|作业|课程报告|[Mm]athematical[ -][Mm]odeling",k.read_text("utf-8")) for k in d.rglob("*.md")))
    record("discovery-"+d.name,ok,dict(links=len(linked)))

record("immutable-inputs",source_hash==files(base/"cases"),{})
record("immutable-suite",json.loads(get("runtime.json"))["suite"]==suite_files(),{})
if len(records) != 84:
    raise SystemExit(f"Expected 84 checks, ran {len(records)}")
print(sum(x["ok"] for x in records),"/",len(records))
sys.exit(int(not all(x["ok"] for x in records)))
