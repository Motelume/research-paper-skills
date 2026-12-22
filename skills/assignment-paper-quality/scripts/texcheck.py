"""Audit literal LaTeX dependencies. Build only reviewed, trusted inputs in a fresh directory."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SOURCES = {".tex",".ltx",".bib",".bbl",".cls",".sty",".bst",".clo",".cfg",".def",
           ".bbx",".cbx",".lbx",".tikz",".pgf",".pdf",".eps",".png",".jpg",".jpeg",
           ".csv",".dat",".txt",".svg",".otf",".ttf",".lua",".tocsrc"}
CMD = re.compile(r"\\(input|include|subfile|bibliography|addbibresource|includegraphics|label|"
                 r"ref|pageref|eqref|autoref|cref|Cref|vref|Vref|nameref|[a-zA-Z]*[cC]ite[a-zA-Z]*|"
                 r"bibitem|documentclass|usepackage|bibliographystyle)\*?\s*(?:\[[^\]]*\]\s*)*\{([^{}]+)\}")
BAD = r"undefined (?:references|citations)|(?:Reference|Citation) .+ undefined|multiply defined|There were errors|missing character:|^! |(?:LaTeX|Package .+) Error:|I couldn't open|Warning--I didn't find|^ERROR -|^FATAL -|^No file .+\.bbl"
RERUN = r"Rerun to get|Label\(s\) may have changed|Please \(re\)run|Please rerun|run LaTeX again"


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1048576),b""):
            h.update(block)
    return h.hexdigest()


def trim(line):
    for j,x in enumerate(line):
        if x=="%" and (j-len(line[:j].rstrip("\\")))%2==0:
            return line[:j]
    return line


def safe(root, rel):
    rel=Path(rel)
    if rel.is_absolute() or rel.drive or ".." in rel.parts or ":" in str(rel):
        raise ValueError(f"nonlocal path: {rel}")
    p=root/rel
    if not p.resolve().is_relative_to(root):
        raise ValueError(f"path outside project: {rel}")
    return p


def debug_log(root, cmd, save):
    exe=shutil.which(cmd[0])
    if not exe or Path(exe).resolve().is_relative_to(root):
        raise ValueError("trusted executable not found: "+cmd[0])
    env=os.environ.copy()
    env.update(openout_any="p",shell_escape="f")
    # Lua font loading opens absolute TeX distribution paths. Preserve the system
    # input policy for LuaLaTeX instead of overriding it for this process.
    if cmd[0]!="lualatex":
        env["openin_any"]="p"
    proc=subprocess.run([exe,*cmd[1:]],cwd=root,env=env,shell=False,timeout=120,
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    (root/save).write_bytes(proc.stdout)
    return dict(command=cmd,returncode=proc.returncode,log=save,executable=exe)


class Audit:
    def __init__(self,args):
        self.a=args
        self.root=args.main.resolve(strict=True).parent
        self.files={}
        self.visited=set()
        self.labels=collections.defaultdict(list)
        self.refs={}
        self.cites={}
        self.keys=collections.defaultdict(list)
        self.graphic_dirs=[Path(".")]
        self.out={"errors":[],"review":[],"files":self.files,"build":"not_requested","pdf":"not_checked",
                  "visual":"requires_inspection","commands":[]}

    def err(self,tag,detail):
        self.out["errors"].append([tag,str(detail)])

    def warn(self,tag,detail):
        self.out["review"].append([tag,str(detail)])

    def add(self,rel):
        p=safe(self.root,rel)
        if p.suffix.lower() not in SOURCES or not p.is_file():
            raise ValueError(f"unsupported or missing input: {rel}")
        self.files[Path(rel).as_posix()]=sha(p)
        return p

    def visit(self,rel):
        rel=Path(rel)
        if rel in self.visited:
            self.warn("repeated_include",rel)
            return
        self.visited.add(rel)
        t=self.add(rel).read_text(encoding="utf-8-sig")
        for n,l in enumerate(t.splitlines(),1):
            if re.search(r"\b(?:TODO|FIXME|TBD|XXX)\b",l,re.I):
                self.warn("unfinished",f"{rel}:{n}")
        t="\n".join(trim(x) for x in t.splitlines())
        t=re.sub(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}.*?\\end\{\1\}",
                 lambda m:"\n"*m[0].count("\n"),t,flags=re.S)
        if re.search(r"\\(?:import|subimport|input\s+[^{\s]|includeonly|externaldocument|(?:c|C)refrange|(?:c|C)ites\b)",t):
            self.warn("complex_source",rel)
        if re.search(r"\\(?:write18|directlua|immediate\\write18)\b",t):
            self.err("review_executable_tex",rel)
        for blob in re.findall(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\}\s*)+)\}",t):
            self.graphic_dirs += [Path(v) for v in re.findall(r"\{([^{}]*)\}",blob)]
        for m in CMD.finditer(t):
            cmd,val=m[1],m[2].strip()
            at=f"{rel.as_posix()}:{t[:m.start()].count(chr(10))+1}"
            if any(x in val for x in ("\\","#","$")):
                self.warn("dynamic",at)
                continue
            values=[s.strip() for s in val.split(",")]
            if cmd=="label":
                self.labels[val].append(at)
            elif cmd.endswith("ref"):
                self.refs.update(dict.fromkeys(values,at))
            elif "cite" in cmd.lower():
                self.cites.update(dict.fromkeys(values,at))
            elif cmd=="bibitem":
                self.keys[val].append(at)
            elif cmd in {"documentclass","usepackage","bibliographystyle"}:
                if cmd=="documentclass":
                    self.out["class"]=val
                for stem in values:
                    name=stem+{"documentclass":".cls","usepackage":".sty","bibliographystyle":".bst"}[cmd]
                    if safe(self.root,name).is_file():
                        self.add(name)
            elif cmd=="includegraphics":
                choices=[d/(val+x) for d in self.graphic_dirs for x in ("",".pdf",".png",".jpg",".jpeg",".eps")]
                found=[p for p in choices if safe(self.root,p).is_file()]
                if not found:
                    self.err("missing_figure",at+" "+val)
                else:
                    self.add(found[0])
                    if len(set(found))>1:
                        self.warn("ambiguous_figure",val)
            elif cmd in ("bibliography","addbibresource"):
                for v in values:
                    name=v if v.lower().endswith(".bib") else v+".bib"
                    if name in self.files:
                        continue
                    if not safe(self.root,name).is_file():
                        self.err("missing_bib",at+" "+name)
                        continue
                    bib=self.add(name).read_text(encoding="utf-8-sig")
                    for entry in re.finditer(r"(?im)^\s*@(\w+)\s*[{(]\s*([^,\s]+)\s*,",bib):
                        if entry[1].lower() not in ("string","comment","preamble"):
                            self.keys[entry[2]].append(name)
            else:
                name=val if Path(val).suffix else val+".tex"
                if safe(self.root,name).is_file():
                    self.visit(name)
                else:
                    self.err("missing_source",at+" "+name)

    def check(self):
        self.visit(self.a.main.name)
        for x in self.a.extra:
            self.add(x)
        for items,k in ((self.labels,"label"),(self.keys,"bibkey")):
            for key,locations in items.items():
                if len(locations)>1:
                    self.err("duplicate_"+k,[key,locations])
        for refs,targets,kind in ((self.refs,self.labels,"ref"),(self.cites,self.keys,"cite")):
            for name,where in refs.items():
                if name not in targets and not (kind=="cite" and name=="*"):
                    self.err("undefined_"+kind,name+" "+where)
        for lab in self.labels.keys()-self.refs.keys():
            if lab.startswith(("fig:","tab:")):
                self.warn("unreferenced",lab)
        if self.a.expect_class and self.a.expect_class!=self.out.get("class"):
            self.err("class_mismatch",self.a.expect_class)
        self.out.update(cited=sorted(self.cites),labels=sorted(self.labels),references=sorted(self.refs))
        if "*" not in self.cites:
            self.out["uncited_keys"]=sorted(self.keys.keys()-self.cites.keys())
        if self.a.out:
            self.build()
        self.out["scope"]="literal TeX/BibTeX checks only; verify custom macros, bibliography facts, venue rules and rendered pages"

    def build(self):
        if not self.a.trusted:
            raise ValueError("inspect TeX and local styles first; --trusted required for building")
        if any(k=="review_executable_tex" for k,_ in self.out["errors"]):
            raise ValueError("manual review of executable markup required")
        stem=self.a.main.stem
        if self.a.main.suffix.lower()!=".tex" or not re.fullmatch(r"[\w][\w .-]*",stem):
            raise ValueError("use a simple .tex root filename")
        d=self.a.out.resolve()
        d.mkdir(parents=True,exist_ok=False)
        for f,h in self.files.items():
            target=safe(d,f)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(safe(self.root,f),target)
            if sha(target)!=h:
                raise ValueError("input changed during staging")
        self.out["build"]="failed"
        def execute(cmd):
            r=debug_log(d,cmd,"run-"+str(len(self.out["commands"])+1)+".txt")
            self.out["commands"].append(r)
            if r["returncode"]:
                self.err("command_failed",r["log"])
                return False
            return True
        latex=[self.a.engine,"-no-shell-escape","-interaction=nonstopmode","-halt-on-error","-file-line-error","./"+self.a.main.name]
        def read(ext):
            p=d/(stem+"."+ext)
            return p.read_text("utf-8",errors="replace") if p.is_file() else ""
        if not execute(latex):
            return
        backend=self.a.bib
        if backend=="auto":
            backend="biber" if read("bcf") else "bibtex" if any("\\bibdata" in p.read_text("utf-8",errors="ignore") for p in d.rglob("*.aux")) else "none"
        if backend!="none" and not execute([backend,stem]):
            return
        for turn in range(4):
            if not execute(latex):
                return
            if turn>=1 and not re.search(RERUN,read("log"),re.I):
                break
        if not (d/(stem+".pdf")).is_file() or not read("log"):
            self.err("missing_output",stem)
            return
        self.out["build"]="compiled"
        font_info=[]
        for line in (read("log")+"\n"+read("blg")).splitlines():
            if re.search(BAD+"|"+RERUN,line,re.I):
                self.err("final_log",line[:260])
            elif re.search(r"^(LaTeX Font Info:|\(Font\))\s+Font shape",line):
                font_info.append(line)
            elif re.search(r"Overfull|Underfull|Warning(?:--|:|\s)|^WARN -|Font shape",line,re.I):
                self.warn("layout_or_warning",line[:260])
        if font_info:
            self.out["font_info"]={"lines":len(font_info),"example":font_info[:2],"see":stem+".log"}
        pdf=d/(stem+".pdf")
        self.out["pdf"]={"sha256":sha(pdf)}
        try:
            from pypdf import PdfReader
            doc=PdfReader(str(pdf))
            count=len(doc.pages)
            self.out["pdf"].update(pages=count,author_metadata_present=bool((doc.metadata or {}).get("/Author")))
            if self.a.page_limit and count>self.a.page_limit:
                self.err("page_limit",count)
            if self.a.anonymous and self.out["pdf"]["author_metadata_present"]:
                self.warn("inspect_author_metadata","nonempty")
            for needle in self.a.forbid:
                if needle.casefold() in str(doc.metadata).casefold():
                    self.err("identity_metadata",needle)
                for n,p in enumerate(doc.pages,1):
                    if needle.casefold() in (p.extract_text() or "").casefold():
                        self.err("identity_page",f"{n}:{needle}")
        except Exception as e:
            self.warn("pdf_unchecked",type(e).__name__)
            if self.a.page_limit or self.a.forbid or self.a.anonymous:
                self.err("required_pdf_check_incomplete","inspect PDF separately")
        if self.a.render:
            execute(["pdftoppm","-r","140","-png",pdf.name,"preview"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("main",type=Path)
    p.add_argument("--extra",action="append",default=[],help="extra local source, relative to main directory")
    p.add_argument("--expect-class")
    p.add_argument("--out",type=Path,help="build in new directory; otherwise static only")
    p.add_argument("--trusted",action="store_true",help="inputs reviewed locally; TeX is not a sandbox")
    p.add_argument("--engine",choices=["pdflatex","xelatex","lualatex"],default="pdflatex")
    p.add_argument("--bib",choices=["auto","none","bibtex","biber"],default="auto")
    p.add_argument("--page-limit",type=int,help="all pages in PDF, including references")
    p.add_argument("--anonymous",action="store_true")
    p.add_argument("--forbid",action="append",default=[],help="explicit identity substring to check")
    p.add_argument("--render",action="store_true")
    args=p.parse_args()
    if not args.out and (args.page_limit or args.anonymous or args.forbid or args.render):
        p.error("PDF checks require --out and --trusted")
    try:
        audit=Audit(args)
        audit.check()
    except (ValueError,OSError,subprocess.SubprocessError,RecursionError) as e:
        print(json.dumps({"incomplete":str(e)},ensure_ascii=False))
        return 2
    print(json.dumps(audit.out,ensure_ascii=False,indent=2))
    return int(bool(audit.out["errors"]))


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
